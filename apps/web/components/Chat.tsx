'use client';
import {useEffect, useRef, useState} from 'react';
import {ArrowUp, ExternalLink, FileText, Globe, MessageCircle, Phone, RotateCcw, ShoppingBag, Sparkles} from 'lucide-react';
import {API, CHAT_LANGUAGE_OPTIONS, ChatMessage, LanguageConfig, streamChat} from '@/lib/api';
import {useSiteBranding} from '@/components/SiteBranding';
import '@/components/chat-templates.css';

const URDU_RTL_RE = /[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]/;
const CHAT_PLACEHOLDERS: Record<string, string> = {
  en: 'Ask a question…',
  hi: 'अपना सवाल पूछें… (Hindi / Hinglish)',
  bn: 'আপনার প্রশ্ন লিখুন… (Bengali / Benglish)',
  te: 'మీ ప్రశ్న అడగండి… (Telugu / Tenglish)',
  ta: 'உங்கள் கேள்வியைக் கேளுங்கள்… (Tamil / Tanglish)',
  ur: 'اپنا سوال پوچھیں… (Urdu / Roman Urdu)',
  ml: 'നിങ്ങളുടെ ചോദ്യം ചോദിക്കൂ… (Malayalam / Manglish)',
  kn: 'ನಿಮ್ಮ ಪ್ರಶ್ನೆ ಕೇಳಿ… (Kannada / Kanglish)',
};

export default function Chat({
  publicKey,
  name,
  greeting='Hi! What can I help you find?',
  color='#d6ff63',
  logo='',
  theme,
  publicView=false,
  preview=false,
  onDone,
  userId='',
  userName='',
  customSend,
  starterPrompts,
  personaConfig,
  pageContext,
  languageConfig,
}:{
  publicKey:string;
  name:string;
  greeting?:string;
  color?:string;
  logo?:string;
  theme?:any;
  publicView?:boolean;
  preview?:boolean;
  onDone?:(meta?:any)=>void;
  userId?:string;
  userName?:string;
  customSend?:(text:string, visitor:string, conversationId:string|null, onEvent:(event:string, data:any)=>void)=>Promise<void>;
  starterPrompts?:string[];
  personaConfig?:any;
  pageContext?:{page?:string;plan?:string;note?:string};
  languageConfig?:LanguageConfig;
}) {
  const [messages,setMessages] = useState<ChatMessage[]>([]), [input,setInput] = useState(''), [busy,setBusy] = useState(false), [error,setError] = useState(''), [chatReady,setChatReady] = useState(!publicView), [logoFailed,setLogoFailed] = useState(false);
  const [selectedLang,setSelectedLang] = useState<string>('');
  const enabledLangs = (languageConfig?.enabled && Array.isArray(languageConfig.languages) && languageConfig.languages.length > 0)
    ? CHAT_LANGUAGE_OPTIONS.filter(l => languageConfig.languages.includes(l.id))
    : [];
  const {name: siteName} = useSiteBranding();
  const conversation = useRef<string|null>(null), visitor = useRef(''), end = useRef<HTMLDivElement>(null);
  const identity = useRef({userId, userName});
  const runtimePageContext = useRef<{page?:string;plan?:string;note?:string}|undefined>(pageContext);
  const newSessionKey = useRef('');
  useEffect(() => {setLogoFailed(false);}, [logo]);
  useEffect(() => {
    if (preview) {setChatReady(true);return;}
    let id = sessionStorage.getItem('af_visitor'); if (!id) {id=crypto.randomUUID(); sessionStorage.setItem('af_visitor',id);} visitor.current=id;
    const params = new URLSearchParams(window.location.search);
    identity.current = {userId: userId || (publicView ? params.get('user_id') : '') || '', userName: userName || (publicView ? params.get('user_name') : '') || ''};
    runtimePageContext.current = pageContext || {
      page: params.get('ctx_page') || undefined,
      plan: params.get('ctx_plan') || undefined,
      note: params.get('ctx_note') || undefined,
    };
    const identityKey = identity.current.userId ? `user:${identity.current.userId}` : `visitor:${id}`;
    newSessionKey.current = `af_new_${publicKey}_${identityKey}`;
    if (!publicView) {setChatReady(true); return;}
    if (localStorage.getItem(newSessionKey.current)) {setChatReady(true); return;}
    const query = `visitor_id=${encodeURIComponent(id)}`;
    fetch(`${API}/api/v1/public/chat/${encodeURIComponent(publicKey)}/history?${query}`)
      .then(response => response.ok ? response.json() : Promise.reject(new Error('Could not restore this conversation.')))
      .then(history => {if (history.conversation_id) {conversation.current=history.conversation_id;setMessages(history.messages || []);}})
      .catch(() => setError('Could not restore your previous conversation.'))
      .finally(() => setChatReady(true));
  }, [publicKey, publicView, userId, userName, preview, pageContext]);
  useEffect(() => {end.current?.scrollIntoView({behavior:'smooth', block:'nearest'});}, [messages]);
  async function send(text:string) {
    if (preview || !text.trim() || busy || !chatReady) return;
    setBusy(true); setError(''); setInput('');
    setMessages(old => [...old,{role:'user',content:text},{role:'assistant',content:''}]);
    try {
      const onStreamEvent = (kind:string,data:any) => {
        if (kind === 'error') throw new Error(data.message);
        if (kind === 'meta') {conversation.current=data.conversation_id;localStorage.removeItem(newSessionKey.current);}
        if (kind === 'done') onDone?.(data);
        setMessages(old => old.map((m,i) => i === old.length-1 ? {...m,...(kind === 'token' ? {content:m.content+data.text} : kind === 'meta' ? {citations:data.citations,confidence:data.confidence} : kind === 'done' ? {model:data.model,abstained:Boolean(data.abstained)} : {})} : m));
      };
      if (customSend) {
        await customSend(text, visitor.current, conversation.current, onStreamEvent);
      } else {
        await streamChat(publicKey,text,visitor.current,conversation.current,onStreamEvent,publicView,identity.current.userId,identity.current.userName,runtimePageContext.current,selectedLang || undefined);
      }
    } catch (err) {setError((err as Error).message);} finally {setBusy(false);}
  }

  const effectivePrompts = (starterPrompts && starterPrompts.length > 0)
    ? starterPrompts.slice(0, 3)
    : (Array.isArray(personaConfig?.starter_prompts) && personaConfig.starter_prompts.length > 0)
      ? personaConfig.starter_prompts.slice(0, 3)
      : [theme?.suggested_prompt || 'What can you help me with?'];
  const portfolio = personaConfig?.portfolio_card;
  const showcaseCards = Array.isArray(personaConfig?.showcase_cards) ? personaConfig.showcase_cards.slice(0, 4) : [];
  const whatsappDigits = String(personaConfig?.whatsapp_number || '').replace(/[^0-9]/g, '');
  const callPhone = String(personaConfig?.call_phone || '').trim();

  const inputIsRtl = selectedLang === 'ur' || URDU_RTL_RE.test(input);
  const chatStyle = {'--agent-color':theme?.accent_color||color,'--chat-surface':theme?.surface_color||'#ffffff','--chat-ink':theme?.text_color||'#252b25','--chat-muted':theme?.muted_color||'#858b80','--chat-radius':`${theme?.corner_radius||16}px`} as React.CSSProperties;
  return <div className={`chat template-${theme?.layout||'classic'}`} style={chatStyle}>
    {theme?.show_header!==false&&<div className="chat-top"><div className="agent-avatar">{theme?.show_avatar===false?null:logo && !logoFailed?<img src={logo} alt={name+' logo'} width={37} height={37} onError={() => setLogoFailed(true)}/>:<Sparkles size={20}/>}</div><div><strong>{name}</strong>{theme?.show_header_subtitle!==false&&<span><i/> {theme?.header_subtitle||'Grounded in your knowledge'}</span>}</div>{enabledLangs.length > 0 && <label className="chat-lang-select" title="Choose preferred language"><Globe size={12}/><select aria-label="Preferred language" value={selectedLang} onChange={e => setSelectedLang(e.target.value)}><option value="">Auto</option>{enabledLangs.map(lang => <option key={lang.id} value={lang.id}>{lang.nativeName}</option>)}</select></label>}{(whatsappDigits || callPhone) && <div className="chat-handoff-pills">{whatsappDigits && <a className="chat-handoff-pill whatsapp" href={`https://wa.me/${whatsappDigits}`} target="_blank" rel="noreferrer"><MessageCircle size={12}/>WhatsApp</a>}{callPhone && <a className="chat-handoff-pill" href={`tel:${callPhone}`}><Phone size={12}/>Call</a>}</div>}{theme?.show_new_chat!==false&&<button className="icon-button chat-new-session" title="Start a new conversation" aria-label="Start a new conversation" onClick={() => {if(preview)return;setMessages([]); conversation.current=null; setError(''); if (publicView) localStorage.setItem(newSessionKey.current, '1');}} disabled={busy||preview}><RotateCcw size={15}/>New chat</button>}</div>}
    {portfolio?.enabled && (portfolio.headline || portfolio.availability || (portfolio.skills && portfolio.skills.length > 0)) && (
      <div className="chat-portfolio-card">
        <div className="chat-portfolio-top">
          <div>
            {portfolio.headline && <strong>{portfolio.headline}</strong>}
            {portfolio.availability && <span className="chat-portfolio-status">{portfolio.availability}</span>}
          </div>
          {portfolio.cta_url && (
            <a className="chat-portfolio-cta" href={portfolio.cta_url} target="_blank" rel="noreferrer">
              {portfolio.cta_label || 'View profile'} <ExternalLink size={12}/>
            </a>
          )}
        </div>
        {Array.isArray(portfolio.skills) && portfolio.skills.length > 0 && (
          <div className="chat-portfolio-skills">
            {portfolio.skills.map((skill: string, idx: number) => <span key={`${idx}-${skill}`}>{skill}</span>)}
          </div>
        )}
      </div>
    )}
    <div className="chat-messages">
      {!messages.length && theme?.show_welcome!==false && <div className="chat-welcome">{theme?.show_welcome_icon!==false&&<div className="welcome-orb"><Sparkles size={27}/></div>}<h3>{theme?.welcome_title||'Your answers start here.'}</h3><p>{greeting}</p>{theme?.show_suggestion!==false&&effectivePrompts.map((promptText:string, idx:number) => <button key={`${idx}-${promptText}`} className="suggestion" disabled={preview} onClick={() => send(promptText)}>{promptText} <ArrowUp size={14}/></button>)}{showcaseCards.length > 0 && <div className="chat-showcase-grid">{showcaseCards.map((card:any, idx:number) => <div key={`${idx}-${card.title}`} className="chat-showcase-card">{card.image_url && <div className="chat-showcase-media"><img src={card.image_url} alt={card.title} loading="lazy" onError={(event) => { event.currentTarget.parentElement?.remove(); }} /></div>}<div className="chat-showcase-head">{card.badge && <span className="chat-showcase-badge">{card.badge}</span>}{card.price && <strong className="chat-showcase-price">{card.price}</strong>}</div><strong><ShoppingBag size={12}/> {card.title}</strong>{card.description && <p>{card.description}</p>}<div className="chat-showcase-actions"><button type="button" disabled={preview} onClick={() => send(`Tell me more about ${card.title}`)}>Ask AI</button>{card.url && <a href={card.url} target="_blank" rel="noreferrer">View <ExternalLink size={11}/></a>}</div></div>)}</div>}</div>}
      {messages.map((m,i) => {
        const isThinking = m.role === 'assistant' && !m.content && busy && i === messages.length - 1;
        const hasInlineCitation = /\[\d+\]/.test(m.content || '');
        const looksUncertain = Boolean(m.abstained) || /\b(i do not know|i don't know|do not mention|does not mention|not mentioned in the provided|not covered in the provided)\b/i.test(m.content || '');
        const showCitations = theme?.show_citations!==false && m.citations && m.citations.length>0 && m.content && (hasInlineCitation || !looksUncertain);
        const msgIsRtl = URDU_RTL_RE.test(m.content || '');
        return <div className={`message ${m.role}`} key={i}>{m.role==='assistant' && <small><Sparkles size={12}/> {name}</small>}<div className="message-body" dir={msgIsRtl ? 'rtl' : undefined} style={msgIsRtl ? {textAlign:'right'} : undefined}>{m.content || (isThinking ? <span className="chat-typing" role="status" aria-label={`${name} is thinking`}><span className="chat-typing-dots" aria-hidden="true"><i/><i/><i/></span><span>Thinking…</span></span> : 'No response received.')}</div>{showCitations && <details className="citations"><summary><FileText size={12}/> {m.citations!.length} sources · {Math.round((m.confidence||0)*100)}% retrieval confidence</summary>{m.citations!.map(c => <div key={c.index}><strong>[{c.index}] {c.source}</strong><p>{c.excerpt}</p></div>)}</details>}</div>;
      })}
      <div ref={end}/>
    </div>
    {error && <div className="error" role="alert">{error}</div>}
    <form className="chat-input" onSubmit={e => {e.preventDefault(); send(input);}}><input aria-label="Your question" dir={inputIsRtl ? 'rtl' : undefined} placeholder={chatReady ? (CHAT_PLACEHOLDERS[selectedLang] || "Ask a question…") : "Restoring your conversation…"} value={input} onChange={e=>setInput(e.target.value)} maxLength={4000} disabled={!chatReady||preview}/><button aria-label="Send message" disabled={preview||!chatReady || busy || !input.trim()}><ArrowUp size={19}/></button></form>
    {theme?.show_footer!==false&&<div className="chat-footer">Powered by <strong>{siteName}</strong> <span>·</span> {theme?.footer_text||'Answers include source evidence'}</div>}
  </div>;
}
