import {useState,useRef,useEffect} from 'react'
import {Search, X, CalendarDays, GraduationCap} from 'lucide-react'

export default function Discover({request,openBooking}) {
  const dialog=useRef(null)
  const version=useRef(0)
  const [term,setTerm]=useState('')
  const [rows,setRows]=useState(null)
  const [department,setDepartment]=useState('')
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  useEffect(()=>()=>{version.current++},[])
  async function search(event){
    event.preventDefault()
    const id=++version.current
    setBusy(true)
    setError('')
    setRows(null)
    setDepartment('')
    try {
      const data=await request('/api/faculty/recommendations?q='+encodeURIComponent(term.trim()))
      if(id===version.current)setRows(data)
    } catch(err){if(id===version.current)setError(err.message)}
    finally {if(id===version.current)setBusy(false)}
  }
  const departments=[...new Set(rows?.map(p=>p.department).filter(Boolean))]
  return <>
    <button className="find-trigger" aria-label="Find faculty" title="Find faculty" onClick={()=>dialog.current.showModal()}><Search size={17}/><span>Find faculty</span></button>
    <dialog ref={dialog} className="directory" aria-labelledby="discover-heading">
      <button className="float-right p-2" aria-label="Close faculty search" onClick={()=>dialog.current.close()}><X size={20}/></button>
      <h2 id="discover-heading" className="text-2xl font-bold">Find faculty</h2>
      <p className="text-slate-600 text-sm mt-2">Search by department or area of expertise. Up to five matching faculty are shown.</p>
      <form className="flex gap-2 my-5" onSubmit={search}>
        <input autoFocus aria-label="Faculty search" required minLength={2} maxLength={500} value={term} onChange={e=>setTerm(e.target.value)} className="border rounded-xl flex-1 min-w-0 px-3" placeholder="Try machine learning"/>
        <button className="bg-blue-900 text-white rounded-xl px-4 py-3" disabled={busy||term.trim().length<2}>Search</button>
      </form>
      {busy&&<p role="status" className="skeleton">Searching faculty…</p>}
      {error&&<p role="alert" className="text-red-700">{error}</p>}
      {rows?.length===0&&<p role="status">No matches found. Try a broader topic or department.</p>}
      {departments.length>1&&<select aria-label="Filter results by department" className="border rounded-lg p-2 max-w-full" value={department} onChange={e=>setDepartment(e.target.value)}><option value="">All matching departments</option>{departments.map(d=><option key={d}>{d}</option>)}</select>}
      {rows?.filter(p=>!department||p.department===department).map(p=><article key={p.id} className="border rounded-2xl p-5 mt-4">
        <div className="flex gap-3 items-center"><GraduationCap className="text-blue-800 shrink-0"/><div><h3 className="font-bold">{p.name}</h3><p className="text-sm text-slate-600">{[p.designation,p.department].filter(Boolean).join(' · ')}</p></div></div>
        {p.bio&&<p className="my-3 text-sm">{p.bio}</p>}
        <div className="flex flex-wrap gap-2 my-3">{p.expertise?.split(/[,;]/).filter(Boolean).map((v,i)=><span key={i} className="bg-blue-50 text-blue-900 text-xs rounded-lg px-2 py-1">{v.trim()}</span>)}</div>
        <button className="flex items-center gap-2 text-blue-900 font-semibold text-sm" onClick={()=>{dialog.current.close();openBooking(p,term.trim())}}><CalendarDays size={17}/>View available slots</button>
      </article>)}
    </dialog>
  </>
}
