"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Pause, Play, RotateCcw, Sparkles } from "lucide-react";

const API=process.env.NEXT_PUBLIC_API_URL||"http://localhost:8000";
type Task={id:number;title:string};
const lengths={Focus:25,"Short break":5,"Long break":15};
export default function FocusPage(){
 const [mode,setMode]=useState<keyof typeof lengths>("Focus");const [seconds,setSeconds]=useState(1500);const [running,setRunning]=useState(false);const [tasks,setTasks]=useState<Task[]>([]);const [task,setTask]=useState("");
 useEffect(()=>{const token=localStorage.getItem("daymark-token");if(token)fetch(`${API}/api/tasks`,{headers:{Authorization:`Bearer ${token}`}}).then(r=>r.json()).then(setTasks).catch(()=>{});},[]);
 useEffect(()=>{if(!running)return;const timer=window.setInterval(()=>setSeconds(s=>{if(s<=1){setRunning(false);const token=localStorage.getItem("daymark-token");if(token)fetch(`${API}/api/focus-sessions`,{method:"POST",headers:{"Content-Type":"application/json",Authorization:`Bearer ${token}`},body:JSON.stringify({duration_minutes:lengths[mode],task_id:task?Number(task):null,kind:mode.toLowerCase().replace(" ","_")})}).catch(()=>{});return 0;}return s-1;}),1000);return()=>window.clearInterval(timer);},[running,mode,task]);
 const change=(value:keyof typeof lengths)=>{setRunning(false);setMode(value);setSeconds(lengths[value]*60);};
 const reset=()=>{setRunning(false);setSeconds(lengths[mode]*60);};
 return <main className="focusPage"><Link href="/" className="focusBack"><ArrowLeft size={16}/>Back to my day</Link><div className="focusCard"><span className="eyebrow"><Sparkles size={13}/> A LITTLE SPACE TO FOCUS</span><h1>{mode==="Focus"?"Settle into one thing.":"Take a little pause."}</h1><p>Give this moment your attention. The rest can wait.</p><div className="focusModes">{(Object.keys(lengths) as (keyof typeof lengths)[]).map(m=><button className={mode===m?"selected":""} key={m} onClick={()=>change(m)}>{m} · {lengths[m]} min</button>)}</div><div className="focusClock">{String(Math.floor(seconds/60)).padStart(2,"0")}<i>:</i>{String(seconds%60).padStart(2,"0")}</div><label className="focusTaskLabel">A little intention<select value={task} onChange={e=>setTask(e.target.value)}><option value="">Just for myself</option>{tasks.filter(t=>!((t as Task&{completed?:boolean}).completed)).map(t=><option key={t.id} value={t.id}>{t.title}</option>)}</select></label><div className="focusControls"><button className="primary" onClick={()=>{if(seconds===0)setSeconds(lengths[mode]*60);setRunning(!running)}}>{running?<Pause size={16}/>:<Play size={16}/>} {running?"Pause":"Begin focus"}</button><button className="softButton" onClick={reset}><RotateCcw size={15}/>Reset</button></div><small className="focusCaption">A small, steady step is enough.</small></div></main>;
}
