'use client';
import {FormEvent, useEffect, useState} from 'react';
import {ArrowRight,BookOpen,Code2,Flame,ShieldCheck} from 'lucide-react';
import {api,API} from '@/lib/api';
import {SiteLogo,SiteName} from './SiteBranding';

export default function AuthGate({onAuthenticated}:{onAuthenticated?:(user:any)=>void}){
  const [signup,setSignup]=useState(false);
  const [name,setName]=useState('');
  const [email,setEmail]=useState('');
  const [password,setPassword]=useState('');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [google,setGoogle]=useState<boolean|null>(null);

  useEffect(()=>{api('/auth/config').then(d=>setGoogle(d.google_enabled)).catch(()=>setGoogle(false));},[]);

  function googleAuth(){
    if(google)window.location.assign(API+'/api/v1/auth/google/start');
    else setError('Google sign-in is not connected yet. Sign in with email and password or configure your Google OAuth client.');
  }

  async function submitCredentials(event:FormEvent){
    event.preventDefault();
    setError('');
    setBusy(true);
    try{
      const payload=signup?{name:name.trim()||'Builder',email:email.trim(),password}:{email:email.trim(),password};
      const user=await api(signup?'/auth/register':'/auth/login',{method:'POST',body:JSON.stringify(payload)});
      if(onAuthenticated)onAuthenticated(user);
      else window.location.reload();
    }catch(e){
      setError((e as Error).message);
    }finally{
      setBusy(false);
    }
  }

  return <main className="auth-page"><div className="auth-story"><a href="/" className="brand"><SiteLogo className="brand-icon" fallback={<div className="brand-icon"><Flame size={22}/></div>} alt=""/><SiteName period/></a><div><span className="badge">YOUR KNOWLEDGE, IN CONVERSATION</span><h1>Helpful bots.<br/>Connected flows.<br/><em>Built by you.</em></h1><p>Bring your knowledge, connect your tools, and create the conversations your customers need.</p><div className="auth-pills"><span><BookOpen size={16}/>Knowledge answers</span><span><Code2 size={16}/>Visual workflows</span><span><ShieldCheck size={16}/>Your workspace</span></div></div><small>Build once. Let your agent take it from there.</small></div><div className="auth-form-wrap"><div className="auth-form"><div className="eyebrow">YOUR NEXT GREAT AGENT STARTS HERE</div><h2>{signup?'Create your workspace':'Welcome back'}</h2><p>{signup?'Create an account with your email or continue with Google.':'Sign in to your agents, workflows, and billing.'}</p><form onSubmit={submitCredentials}>{signup&&<label>Name<input required maxLength={80} autoComplete="name" placeholder="Your name" value={name} onChange={e=>setName(e.target.value)}/></label>}<label>Email<input type="email" required maxLength={254} autoComplete="email" placeholder="you@company.com" value={email} onChange={e=>setEmail(e.target.value)}/></label><label>Password<input type="password" required minLength={10} maxLength={128} autoComplete={signup?'new-password':'current-password'} placeholder="At least 10 characters" value={password} onChange={e=>setPassword(e.target.value)}/></label>{error&&<div className="error" role="alert">{error}</div>}<button type="submit" className="primary full" disabled={busy}>{busy?(signup?'Creating workspace…':'Signing in…'):(signup?'Create workspace':'Sign in')}<ArrowRight size={15}/></button></form><div className="auth-divider"><span/>or<span/></div><button type="button" className="google-auth-button full" disabled={google===null||busy} onClick={googleAuth}><span className="google-letter">G</span>{signup?'Continue with Google':'Sign in with Google'}</button>{google===false&&<p className="google-setup-hint">Google {signup?'sign-up':'sign-in'} needs <a href="/setup" target="_blank" rel="noreferrer">workspace setup</a>.</p>}<p className="auth-switch">{signup?'Already have an account?':'New here?'}<button type="button" onClick={()=>{setSignup(!signup);setError('');}}>{signup?'Sign in':'Create an account'}</button></p><div className="auth-trust"><ShieldCheck size={15}/>{signup?'Quick and secure registration':'Your account stays protected'}</div></div></div></main>;
}
