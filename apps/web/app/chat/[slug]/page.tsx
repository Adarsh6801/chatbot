'use client';
import {use, useEffect, useState} from 'react';
import Chat from '@/components/Chat';
import {API, api} from '@/lib/api';

function resolvePublicLogoUrl(publicKey: string, logo?: string) {
  const value = (logo || '').trim();
  if (!value) return '';
  if (value.startsWith('s3://')) {
    const version = value.split('/').pop() || value;
    return `${API}/api/v1/public/bots/${encodeURIComponent(publicKey)}/logo?v=${encodeURIComponent(version)}`;
  }
  const suffix = `/api/v1/public/bots/${publicKey}/logo`;
  const idx = value.indexOf(suffix);
  if (idx !== -1) {
    return `${API}${value.slice(idx)}`;
  }
  return value;
}

export default function HostedChat({params}:{params:Promise<{slug:string}>}) {
  const {slug}=use(params), [bot,setBot]=useState<any>(null), [error,setError]=useState('');
  useEffect(()=>{api('/public/bots/'+slug,{cache:'no-store'}).then(setBot).catch(e=>setError(e.message));},[slug]);
  const logoUrl = bot ? resolvePublicLogoUrl(bot.public_key, bot.widget_config?.logo) : '';
  return <main className={`hosted-chat hosted-${bot?.widget_config?.chat_theme?.layout||'classic'}`}>{error?<div className="panel"><h2>Agent unavailable</h2><p>{error}</p></div>:bot?<Chat publicView publicKey={bot.public_key} name={bot.name} greeting={bot.widget_config.greeting} color={bot.widget_config.color} logo={logoUrl} theme={bot.widget_config.chat_theme} personaConfig={bot.widget_config.persona} languageConfig={bot.widget_config.language_config}/>:<p>Connecting to your agent…</p>}</main>;
}
