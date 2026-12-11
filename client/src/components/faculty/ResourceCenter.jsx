import React, { useState } from 'react';
import { Upload, FileText, Plus, Trash2, Cpu, CheckCircle } from 'lucide-react';

export default function ResourceCenter() {
  const [resources, setResources] = useState([]);
  const [error,setError]=useState('');
  const addFile = file => {
    if(!file) return;
    if(!/\.(pdf|docx?|txt)$/i.test(file.name)||file.size>10485760){
      setError('Choose a PDF, Word or text file up to 10 MB.');return;
    }
    setError('');
    setResources(prev=>[{id:crypto.randomUUID?.() ?? String(Date.now() + Math.random()),title:file.name,file,type:file.name.split('.').pop().toUpperCase(),size:Math.ceil(file.size/1024)+' KB',updatedAt:'Just now',ragStatus:'Local'},...prev]);
  };
  const download = item => {
    const url=URL.createObjectURL(item.file);
    const link=document.createElement('a');
    link.href=url;link.download=item.title;link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  const [textInputTitle, setTextInputTitle] = useState('');
  const [textContent, setTextContent] = useState('');

  const handleAddTextResource = (e) => {
    e.preventDefault();
    if (!textInputTitle.trim() || !textContent.trim()) return;

    const newRes = {
      id: Date.now(),
      title: textInputTitle,
      type: 'Text File',
      size: `${Math.ceil(new Blob([textContent]).size / 1024)} KB`,
      updatedAt: 'Just now',
      file: new Blob([textContent],{type:'text/plain'}),ragStatus: 'Local'
    };

    setResources(prev => [newRes, ...prev]);
    setTextInputTitle('');
    setTextContent('');
  };

  const handleDelete = (id) => {
    setResources(prev => prev.filter((r) => r.id !== id));
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Resource Center</h1>
        <p className="text-sm text-slate-500">
          Prepare files and notes locally. Download drafts before leaving this tab. Publishing to Bodhi is unavailable.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Upload & Add Form */}
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-4">
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <Plus className="w-4 h-4 text-blue-900" />
            <span>Prepare a resource</span>
          </h2>

          {/* Drag & Drop Box */}
          <label onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();addFile(e.dataTransfer.files[0])}} className="block focus-within:ring-2 border-2 border-dashed border-slate-200 hover:border-blue-900/40 rounded-xl p-6 text-center bg-slate-50/50 cursor-pointer transition-all">
            <input type="file" className="sr-only" accept=".pdf,.doc,.docx,.txt" onChange={e=>{addFile(e.target.files[0]);e.target.value=''}}/><Upload className="w-8 h-8 text-blue-900 mx-auto mb-2" />
            <p className="text-xs font-bold text-slate-700">Choose a file or drag it here</p>
            <p className="text-[11px] text-slate-400 mt-1">Supports PDF, DOC, TXT up to 10MB</p>
          </label>{error&&<p role="alert">{error}</p>}

          <div className="relative flex py-1 items-center">
            <div className="flex-grow border-t border-slate-200"></div>
            <span className="flex-shrink mx-3 text-[11px] text-slate-400 font-bold uppercase">Or Paste Text</span>
            <div className="flex-grow border-t border-slate-200"></div>
          </div>

          {/* Manual Text Editor Form */}
          <form onSubmit={handleAddTextResource} className="space-y-3">
            <div>
              <label className="block text-xs font-bold text-slate-600 mb-1">Document Title</label>
              <input
                type="text"
                placeholder="e.g. Mid-Sem Assignment Syllabus & Rules"
                value={textInputTitle}
                onChange={(e) => setTextInputTitle(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-900/20"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-600 mb-1">Content Body</label>
              <textarea
                rows="4"
                placeholder="Paste course notes, exam policies, or consultation guidelines here..."
                value={textContent}
                onChange={(e) => setTextContent(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-900/20 resize-none"
              ></textarea>
            </div>

            <button
              type="submit" disabled={!textInputTitle.trim() || !textContent.trim()}
              className="w-full py-2.5 bg-blue-900 text-white rounded-xl text-xs font-semibold hover:bg-blue-800 flex items-center justify-center gap-2 transition-colors"
            >
              <Cpu className="w-4 h-4" />
              <span>Save text draft</span>
            </button>
          </form>
        </div>

        {/* Existing Resources List */}
        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-4">
          <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <FileText className="w-4 h-4 text-blue-900" />
            <span>Session drafts</span>
          </h2>

          <div className="space-y-3">
            {!resources.length&&<p className="text-sm text-slate-500">Your files and notes will appear here.</p>}{resources.map((res) => (
              <div
                key={res.id}
                className="p-4 rounded-xl border border-slate-200 hover:border-slate-300 bg-slate-50/50 flex items-center justify-between gap-3 transition-all"
              >
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-lg bg-blue-100 text-blue-900 flex items-center justify-center shrink-0">
                    <FileText className="w-4 h-4" />
                  </div>
                  <div>
                    <h4 className="text-xs font-bold text-slate-900 leading-tight"><button className="underline text-left break-all" onClick={()=>download(res)}>Download {res.title}</button></h4>
                    <p className="text-[11px] text-slate-400 mt-1">
                      {res.type} • {res.size} • Updated {res.updatedAt}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-green-100 text-green-700 flex items-center gap-1">
                    <CheckCircle className="w-3 h-3" />
                    {res.ragStatus}
                  </span>
                  <button
                    aria-label="Delete draft" onClick={() => handleDelete(res.id)}
                    className="p-1.5 text-slate-400 hover:text-red-600 rounded-lg transition-colors"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}