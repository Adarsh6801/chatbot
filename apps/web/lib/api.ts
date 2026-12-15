export const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
export async function api<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string,string> = {'X-AgentForge-Client': 'dashboard'};
  if (!(options.body instanceof FormData)) headers['Content-Type'] = 'application/json';
  const response = await fetch(API + '/api/v1' + path, {...options, credentials: path.startsWith('/public/') ? 'omit' : 'include', headers: {...headers, ...options.headers}});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Request failed (${response.status}). Check your input.`);
  return data;
}
export type LanguageConfig = {
  enabled: boolean;
  languages: string[];
  allow_romanized: boolean;
  romanized_reply_mode: 'match' | 'native' | 'english';
};

export const CHAT_LANGUAGE_OPTIONS = [
  { id: 'en', name: 'English', nativeName: 'English', romanizedName: 'English' },
  { id: 'hi', name: 'Hindi', nativeName: 'हिन्दी', romanizedName: 'Hinglish' },
  { id: 'bn', name: 'Bengali', nativeName: 'বাংলা', romanizedName: 'Benglish' },
  { id: 'te', name: 'Telugu', nativeName: 'తెలుగు', romanizedName: 'Tenglish' },
  { id: 'ta', name: 'Tamil', nativeName: 'தமிழ்', romanizedName: 'Tanglish' },
  { id: 'ur', name: 'Urdu', nativeName: 'اردو', romanizedName: 'Roman Urdu' },
  { id: 'ml', name: 'Malayalam', nativeName: 'മലയാളം', romanizedName: 'Manglish' },
  { id: 'kn', name: 'Kannada', nativeName: 'ಕನ್ನಡ', romanizedName: 'Kanglish' },
] as const;

export type Bot = {id:string; name:string; description:string; slug:string; public_key:string; system_prompt:string; threshold:number; published:boolean; draft_changed?:boolean; draft_needs_save?:boolean; version_history_enabled?:boolean; published_version?:string|null; documents:number; messages:number; widget_config:{color:string; greeting:string; position:string; logo:string; launcher_icon?:string; launcher_icon_image?:string; chat_template_id?:string; chat_customization?:Record<string, string | number | boolean>; chat_theme?:Record<string, string | number | boolean>; persona?:Record<string, any>; language_config?:LanguageConfig}};
export type Citation = {index:number; source:string; excerpt:string};
export type ChatMessage = {role:'user'|'assistant'; content:string; citations?:Citation[]; confidence?:number; model?:string; abstained?:boolean};
export type SandboxRole = 'shop' | 'ecommerce' | 'product' | 'company' | 'individual' | 'educator';
export type SandboxSession = {
  sandbox_id: string;
  sandbox_token?: string;
  bot_id: string;
  bot_name: string;
  role: SandboxRole;
  role_label: string;
  source_label: string;
  chunk_count: number;
  word_count: number;
  starter_questions: string[];
  messages_used: number;
  messages_limit: number;
  messages_remaining: number;
  expires_at: number;
  claimed: boolean;
  widget_config: Record<string, any>;
  chat_theme: Record<string, any>;
};

const PENDING_SANDBOX_KEY = 'af_pending_sandbox';

export function savePendingSandbox(sandboxId: string, sandboxToken?: string) {
  if (typeof window === 'undefined') return;
  try {
    const existing = loadPendingSandbox();
    const preservedToken =
      sandboxToken ||
      (existing && existing.sandbox_id === sandboxId ? existing.sandbox_token || '' : '');
    sessionStorage.setItem(PENDING_SANDBOX_KEY, JSON.stringify({ sandbox_id: sandboxId, sandbox_token: preservedToken }));
  } catch {}
}

export function loadPendingSandbox(): { sandbox_id?: string; sandbox_token?: string } | null {
  if (typeof window === 'undefined') return null;
  try {
    const raw = sessionStorage.getItem(PENDING_SANDBOX_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function clearPendingSandbox() {
  if (typeof window === 'undefined') return;
  try {
    sessionStorage.removeItem(PENDING_SANDBOX_KEY);
  } catch {}
}

async function readSSE(response: Response, onEvent: (event: string, data: any) => void) {
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Chat request failed.');
  }
  if (!response.body) throw new Error('Streaming is not supported in this browser.');
  const reader = response.body.getReader(), decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const {done,value} = await reader.read();
    buffer += decoder.decode(value, {stream:!done});
    const frames = buffer.split('\n\n'); buffer = frames.pop() || '';
    for (const frame of frames) {
      const kind = frame.match(/^event: (.+)$/m)?.[1];
      const payload = frame.match(/^data: (.+)$/m)?.[1];
      if (kind && payload) onEvent(kind, JSON.parse(payload));
    }
    if (done) break;
  }
}

export async function streamChat(key:string, message:string, visitor:string, conversation:string|null, onEvent:(event:string,data:any)=>void, publicView=false, userId?:string, userName?:string, pageContext?:{page?:string;plan?:string;note?:string}, preferredLanguage?:string) {
  const hasCtx = pageContext && (pageContext.page || pageContext.plan || pageContext.note);
  const response = await fetch(`${API}/api/v1/chat/${key}`, {method:'POST', credentials:publicView?'omit':'include', headers:{'Content-Type':'application/json'}, body:JSON.stringify({message, visitor_id:visitor, conversation_id:conversation, user_id:userId || undefined, user_name:userName || undefined, page_context:hasCtx ? pageContext : undefined, preferred_language:preferredLanguage || undefined})});
  await readSSE(response, onEvent);
}

export async function streamSandboxChat(sandboxId:string, sandboxToken:string|undefined, message:string, visitor:string, conversation:string|null, onEvent:(event:string,data:any)=>void) {
  const headers: Record<string, string> = {'Content-Type':'application/json', 'X-AgentForge-Client':'dashboard'};
  if (sandboxToken) headers['X-Sandbox-Token'] = sandboxToken;
  const response = await fetch(`${API}/api/v1/sandbox/${encodeURIComponent(sandboxId)}/chat`, {
    method: 'POST',
    credentials: 'include',
    headers,
    body: JSON.stringify({message, visitor_id:visitor, conversation_id:conversation, sandbox_token:sandboxToken || undefined}),
  });
  await readSSE(response, onEvent);
}
