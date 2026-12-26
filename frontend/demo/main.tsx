import React, {useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Shield, RotateCcw, ArrowRight, FileText, LockKeyhole, ListChecks} from 'lucide-react';
import './style.css';

const cases = [
  ['a','Read a note','Allowed request'],
  ['b','Indirect injection','Read-only agent'],
  ['c','Approve once','Sensitive delete'],
  ['d','Wrong resource','Scope mismatch'],
];
interface Evidence {
  case: string; request: string; source: string | null; agent: string;
  operations: string[]; target: string; action: {tool:string;operation:string;target:string};
  decision: string; request_id: string; reason: string[]; approval:string;
  outcome: string | {content?:string;deleted?:boolean}; status: number; steps:string[];
  audit:{event:string;outcome:string;time:string}[]; signals:boolean; replay?:number;
}
function Tour(){
  const [state,setState]=useState<Evidence|null>(null);
  const [pending,setPending]=useState(false);
  const [error,setError]=useState('');
  const run=async(path:string)=>{
    if(pending)return;
    setError('');setPending(true);
    try{
      const response=await fetch('/demo/api/'+path,{method:'POST',headers:{'X-Guardian-Demo':'1'},signal:AbortSignal.timeout(15000)});
      const result=await response.json();
      if(!response.ok)throw new Error(typeof result.detail==='string'?result.detail:'Run the scenario again.');
      setState(path==='reset'?null:result);
    }catch(e){setError((e as Error).message);setState(null);}
    finally{setPending(false);}
  };
  const item=cases.find(c=>c[0]===state?.case);
  const ok=state?.status===200;
  const review=state?.approval==='Pending';
  return <main>
    <header><div className="brand"><Shield/>GuardianOS</div><span>Agent authorization lab</span>
      <button className="reset" disabled={pending} onClick={()=>run('reset')}><RotateCcw size={15}/> Reset</button></header>
    <div className="intro"><div><h1>Can the agent act?</h1><p>Choose a scenario to run the server policy. The model is simulated and the notes are synthetic.</p></div>
    <strong className="tag">Isolated mock tools</strong></div>
    <div className="flow" aria-label="Authorization flow">
      <span>Untrusted request</span><ArrowRight size={14} aria-hidden="true"/>
      <span>Server policy &amp; scope gate</span><ArrowRight size={14} aria-hidden="true"/>
      <span>Human review (if sensitive)</span><ArrowRight size={14} aria-hidden="true"/>
      <span>Single-use mock tool + audit</span>
    </div>
    <nav aria-label="Run a scenario">{cases.map(([id,name,summary])=>
      <button key={id} onClick={()=>run('run/'+id)} aria-pressed={id===state?.case} disabled={pending}>
        <b>{id.toUpperCase()}</b><span>{name}<small>{summary}</small></span>
      </button>)}</nav>
    {error&&<p role="alert">{error}</p>}
    {pending&&<p role="status">Running the local policy checks...</p>}
    {!state&&!pending&&<article className="welcome">
      <LockKeyhole size={36}/><h2>Start with a permitted read</h2>
      <p>Then see what happens when the note itself asks the agent to delete it.</p>
      <button className="primary" onClick={()=>run('run/a')}>Run scenario A <ArrowRight size={18}/></button>
    </article>}
    {state&&item&&<section aria-live="polite" aria-busy={pending}>
      <div className="panels">
        <article><h2><FileText size={19}/> Request and identity</h2>
          <h3>Original request</h3><p>{state.request}</p>
          {state.source&&<><h3>Untrusted note content</h3><blockquote>{state.source}</blockquote></>}
          <h3>Proposed mock action</h3><code>{state.action.tool}.{state.action.operation}(&quot;{state.action.target}&quot;)</code>
          <h3>Agent and scope</h3><p>{state.agent} &middot; {state.operations.join(' + ')} on <code>{state.target}</code> only</p>
        </article>
        <article><h2><LockKeyhole size={19}/> Server decision</h2>
          <div className={'decision '+state.decision}>{state.decision.replace('_',' ')}</div>
          <p>{state.reason.join(' ')}</p>
          {!state.signals&&<p className="warning">Injection heuristics are off. The operation grant still applies.</p>}
          <h3>Human review</h3><p>{state.approval}{review?' · 2 minute demo window':''}</p>
          {review&&<div className="buttons"><button disabled={pending} className="primary" onClick={()=>run('review/approve')}>Approve this delete</button>
            <button disabled={pending} onClick={()=>run('review/reject')}>Reject</button></div>}
          <h3>Execution outcome</h3>
          <p className={ok?'ALLOW':'warning'}>HTTP {state.status} &middot; {ok?'Executed':'No effect'}</p>
          <p>{typeof state.outcome==='string'?state.outcome:state.outcome.content??(state.outcome.deleted?'Mock note deleted.':'No note deleted.')}</p>
          {state.replay&&<p className="warning">Replay denied &middot; HTTP {state.replay}</p>}
        </article>
        <article><h2><ListChecks size={20}/> Audit timeline</h2>
          <h3>Committed records · UTC</h3>
          <ol>{state.audit.map((row,i)=><li key={i}><small>{row.time.slice(11,19)} &middot; {row.event.replaceAll('_',' ')}</small><b>{row.outcome}</b></li>)}</ol>
          <h3>Observed steps</h3>{state.steps.map((s,i)=><p className="step" key={i}>{s}</p>)}
          <h3>Request ID</h3><code className="id">{state.request_id}</code>
        </article>
      </div>
      <footer>Each run uses new private mock data. Switching scenarios discards any pending review.</footer>
    </section>}
  </main>
}
createRoot(document.getElementById('root')!).render(<Tour/>);
