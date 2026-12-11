
import os
import json
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS

from config import (
    KNOWLEDGE_BASE_PATH,
    VECTOR_STORE_PATH,
    EMBEDDING_MODEL,
    CHUNK_SIZE,
    CHUNK_OVERLAP
)


# ============================================================
# 1. HELPER FUNCTION: CONVERT FACULTY JSON INTO TEXT
# ============================================================

def faculty_to_text(record):

    fields = {
        "Faculty ID": "faculty_id",
        "Name": "name",
        "Department": "department",
        "Designation": "designation",
        "Qualifications": "qualifications",
        "Experience": "experience_years",
        "Primary Expertise": "primary_expertise",
        "Secondary Expertise": "secondary_expertise",
        "Teaching Expertise": "teaching_expertise",
        "Research Expertise": "research_expertise",
        "Mentorship Expertise": "mentorship_expertise",
        "Subjects Taught": "subjects_taught",
        "Technical Skills": "technical_skills",
        "Research Interests": "research_interests",
        "Research Domains": "research_domains",
        "Mentorship Domains": "mentorship_domains",
        "Publications": "publications_and_achievements",
        "Professional Experience": "projects_and_professional_experience",
        "Example Projects": "example_project_topics",
        "Preferred Consultation Topics": "preferred_consultation_topics",
        "Office Location": "office_location",
        "Consultation Mode": "consultation_mode",
        "Consultation Days": "consultation_days",
        "Consultation Hours": "consultation_hours"
    }

    content = []

    for label, key in fields.items():

        value = record.get(key)

        if value is None or value == "":
            continue

        if isinstance(value, (list, tuple)):
            value = ", ".join(map(str, value))

        elif isinstance(value, dict):
            value = json.dumps(value, ensure_ascii=False)

        content.append(f"{label}: {value}")

    return "\n".join(content)


# ============================================================
# 2. LOAD PDF AND JSON DOCUMENTS
# ============================================================

def load_documents():

    documents = []

    knowledge_base = Path(KNOWLEDGE_BASE_PATH)

    # Validate knowledge base directory
    if not knowledge_base.exists():
        raise FileNotFoundError(
            f"Knowledge base directory does not exist: {knowledge_base}"
        )

    if not knowledge_base.is_dir():
        raise NotADirectoryError(
            f"Knowledge base path is not a directory: {knowledge_base}"
        )

    files = sorted(knowledge_base.iterdir())

    if not files:
        print("Knowledge base directory is empty.")
        return documents

    for file_path in files:

        if not file_path.is_file():
            continue

        filename = file_path.name

        # ----------------------------------------------------
        # PDF DOCUMENTS
        # ----------------------------------------------------

        if file_path.suffix.lower() == ".pdf":

            print(f"\nLoading PDF: {filename}")

            try:
                # Use PyPDFLoader instead of PyMuPDFLoader.
                # This avoids the native MuPDF DLL dependency.
                loader = PyPDFLoader(str(file_path))

                pdf_documents = loader.load()

                if not pdf_documents:
                    print(f"Warning: No content extracted from {filename}")
                    continue

                for doc in pdf_documents:

                    doc.metadata["source"] = filename
                    doc.metadata["document_type"] = "pdf"

                documents.extend(pdf_documents)

                print(
                    f"Successfully loaded {len(pdf_documents)} pages "
                    f"from {filename}"
                )

            except Exception as e:

                print(f"Error loading PDF {filename}: {e}")
                raise

        # ----------------------------------------------------
        # JSON DOCUMENTS
        # ----------------------------------------------------

        elif file_path.suffix.lower() == ".json":

            print(f"\nLoading JSON: {filename}")

            try:

                with open(
                    file_path,
                    "r",
                    encoding="utf-8"
                ) as file:

                    data = json.load(file)

                print("JSON root type:", type(data).__name__)

                # Support multiple JSON structures
                if isinstance(data, dict):

                    if isinstance(data.get("faculty"), list):
                        records = data["faculty"]

                    elif "faculty_id" in data or "name" in data:
                        records = [data]

                    else:
                        records = []

                elif isinstance(data, list):
                    records = data

                else:
                    records = []

                print(
                    f"Total faculty records found: {len(records)}"
                )

                for record in records:

                    if not isinstance(record, dict):
                        print(
                            f"Skipping invalid record in {filename}"
                        )
                        continue

                    content = faculty_to_text(record)

                    if not content.strip():
                        print("Skipping empty faculty profile.")
                        continue

                    faculty_id = str(
                        record.get("faculty_id", "")
                    )

                    documents.append(
                        Document(
                            page_content=content,
                            metadata={
                                "source": filename,
                                "document_type": "json",
                                "faculty_id": faculty_id
                            }
                        )
                    )

                print(
                    f"Successfully processed {len(records)} "
                    f"faculty records from {filename}"
                )

            except (json.JSONDecodeError, OSError) as e:

                print(f"Error reading JSON {filename}: {e}")
                raise

        else:

            print(f"Skipping unsupported file: {filename}")

    return documents


# ============================================================
# 3. SPLIT DOCUMENTS INTO CHUNKS
# ============================================================

def split_documents(documents):

    if not documents:
        return []

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=[
            "\n\n",
            "\n",
            ". ",
            " ",
            ""
        ]
    )

    # Separate PDF pages and JSON faculty profiles
    pdf_documents = [
        doc for doc in documents
        if doc.metadata.get("document_type") == "pdf"
    ]

    json_documents = [
        doc for doc in documents
        if doc.metadata.get("document_type") == "json"
    ]

    # Split PDF documents into smaller chunks
    pdf_chunks = splitter.split_documents(pdf_documents)

    # Keep individual faculty profiles intact
    json_chunks = json_documents

    chunks = pdf_chunks + json_chunks

    return chunks


# ============================================================
# 4. GENERATE EMBEDDINGS
# ============================================================

def create_embeddings():

    print(f"Embedding model: {EMBEDDING_MODEL}")

    embeddings = HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        model_kwargs={
            "device": "cpu"
        },
        encode_kwargs={
            "normalize_embeddings": True
        }
    )

    return embeddings


# ============================================================
# 5. CREATE AND SAVE FAISS VECTOR STORE
# ============================================================

def create_vector_store(chunks, embeddings):

    if not chunks:
        raise ValueError(
            "No document chunks available for indexing."
        )

    print("Generating embeddings and building FAISS index...")

    vector_store = FAISS.from_documents(
        documents=chunks,
        embedding=embeddings
    )

    # Create vector store directory if it doesn't exist
    os.makedirs(
        VECTOR_STORE_PATH,
        exist_ok=True
    )

    # Save FAISS index locally
    vector_store.save_local(
        VECTOR_STORE_PATH
    )

    print("FAISS vector store saved successfully.")

    return vector_store


# ============================================================
# 6. MAIN EXECUTION
# ============================================================

def main():

    print("\n========== RAG INGESTION STARTED ==========\n")

    # --------------------------------------------------------
    # STEP 1: LOAD DOCUMENTS
    # --------------------------------------------------------

    print("Step 1: Loading knowledge-base documents...")

    documents = load_documents()

    if not documents:

        print("\nNo PDF or JSON documents found!")
        return

    print(
        f"\nTotal loaded documents/pages: {len(documents)}"
    )

    # --------------------------------------------------------
    # STEP 2: SPLIT DOCUMENTS
    # --------------------------------------------------------

    print("\nStep 2: Splitting documents...")

    chunks = split_documents(documents)

    if not chunks:

        print("No document chunks generated!")
        return

    print(
        f"Total generated chunks: {len(chunks)}"
    )

    # Count document types
    pdf_chunks = sum(
        1 for chunk in chunks
        if chunk.metadata.get("document_type") == "pdf"
    )

    json_chunks = sum(
        1 for chunk in chunks
        if chunk.metadata.get("document_type") == "json"
    )

    print(f"PDF chunks: {pdf_chunks}")
    print(f"JSON profiles: {json_chunks}")

    # --------------------------------------------------------
    # STEP 3: LOAD EMBEDDING MODEL
    # --------------------------------------------------------

    print("\nStep 3: Loading embedding model...")

    embeddings = create_embeddings()

    print("Embedding model loaded successfully.")

    # --------------------------------------------------------
    # STEP 4: CREATE FAISS VECTOR STORE
    # --------------------------------------------------------

    print("\nStep 4: Creating FAISS vector index...")

    create_vector_store(
        chunks,
        embeddings
    )

    # --------------------------------------------------------
    # STEP 5: COMPLETION SUMMARY
    # --------------------------------------------------------

    print("\n========== INGESTION COMPLETED ==========")

    print(f"Total indexed chunks: {len(chunks)}")

    print(f"PDF chunks indexed: {pdf_chunks}")

    print(f"JSON faculty profiles indexed: {json_chunks}")

    print(
        f"Vector store saved at: {VECTOR_STORE_PATH}"
    )

    print("\nYour RAG knowledge base is ready!")


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()
