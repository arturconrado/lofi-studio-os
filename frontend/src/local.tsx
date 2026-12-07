import { render } from 'preact';
import { useEffect, useState } from 'preact/hooks';
import './local.css';

type Health = { ffmpeg: boolean; ffprobe: boolean; key_configured: boolean; model: string; data_dir: string; containerized: boolean; host_outputs: string; short_limit_seconds:number; models: { id: string; name: string; usd_per_track: string }[] };
type Input = { id: string; name: string; kind: string; duration: number | null };
type Output = { kind: string; filename: string; source: string; bytes: number };
type Job = { id: string; title: string; status: string; detail: string; outputs: Output[]; folder: string; reported_usd: number; reserved_usd: number; spec: Spec; editorial_feedback?: string };
type Spec = { title: string; outputs: string[]; audio_mode: string; audio_id: string | null; visual_id: string | null; seconds: number; short_start: number; short_seconds: number; loop_visual: boolean; theme: string; music_brief: string; quality: string };
type Quote = { tracks: number; images: number; estimated_usd: number; model: string; spec_sha256: string };
type DeliveryReport = { sha256: string; verdict: 'APPROVED'|'REJECTED'|'INDETERMINATE'; stale?: boolean; message?: string; measurements?: {audio?:{integrated_lufs:number|null;lra_lu:number|null;true_peak_dbtp:number|null}}; rules: {id:string;measured:unknown;target:unknown;tolerance:unknown;distance:number|null;status:string;why:string;fix:string;command:string;measurement_command:string}[] };

const defaults: Spec = { title: '', outputs: ['music'], audio_mode: 'upload', audio_id: null, visual_id: null,
  seconds: 60, short_start: 0, short_seconds: 30, loop_visual: false, theme: '', music_brief: '', quality: 'standard' };

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try { response = await fetch(url, init); }
  catch { throw new Error('Não consegui acessar o estúdio. Abra o Docker Desktop e execute ./scripts/start-docker-local.sh na pasta do projeto.'); }
  const data = await response.json().catch(() => ({ detail: 'O estúdio interrompeu a conexão. Confira o terminal.' }));
  if (!response.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail || data);
    throw new Error(detail);
  }
  return data as T;
}

const ruleTitle: Record<string,string> = {
  'short.duration':'Duração de Short','short.aspect':'Formato do vídeo','video.container':'Arquivo MP4',
  'video.codec':'Compressão do vídeo','audio.codec':'Compressão do áudio','audio.sample_rate':'Frequência do áudio',
  'audio.channels':'Canais de áudio','audio.bitrate':'Qualidade do áudio','video.bitrate_1080_sdr':'Qualidade do vídeo',
  'audio.loudness':'Volume percebido','audio.true_peak':'Pico do áudio','video.black_frames':'Quadros pretos',
  'audio.silence':'Trechos silenciosos','av.drift':'Sincronia do som e imagem','video.decode':'Leitura completa do vídeo',
  'metadata.title':'Título','metadata.description':'Descrição','metadata.tags':'Tags','rights.human':'Direitos de uso',
  'content_id.human':'Content ID','editorial.human':'Revisão editorial',
  'thumbnail.size':'Tamanho da miniatura','thumbnail.project_size':'Tamanho recomendado da miniatura',
  'thumbnail.width':'Largura da miniatura','thumbnail.aspect':'Formato da miniatura',
};

function DeliveryCheck({job, file}: {job:Job; file:Output}) {
  const [report,setReport]=useState<DeliveryReport|null>(null), [busy,setBusy]=useState(false), [fixNote,setFixNote]=useState('');
  const [notes,setNotes]=useState<Record<string,string>>({}), [decisions,setDecisions]=useState<Record<string,boolean>>({});
  const url=`/api/local/jobs/${job.id}/delivery-check/${encodeURIComponent(file.filename)}`;
  useEffect(()=>{void request<DeliveryReport>(url).then(setReport).catch(()=>setReport(null));},[url]);
  const run=async()=>{
    setBusy(true);
    try {
      const human:Record<string,unknown>={};
      for(const id of ['rights.human','content_id.human','editorial.human']) if(decisions[id]) human[id]={decision:'approved',evidence:notes[id]||''};
      setReport(await request<DeliveryReport>(`/api/local/jobs/${job.id}/delivery-check`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({filename:file.filename,kind:file.kind,title:job.title,decisions:human})}));
    } catch(e) { setReport({sha256:'',verdict:'INDETERMINATE',rules:[],message:(e as Error).message}); }
    finally {setBusy(false);}
  };
  const copy=async(text:string)=>{try{await navigator.clipboard.writeText(text);}catch{}};
  const fix=async(rule_id:string)=>{
    setBusy(true);setFixNote('');
    try { const human:Record<string,unknown>={};for(const id of ['rights.human','content_id.human','editorial.human'])if(decisions[id])human[id]={decision:'approved',evidence:notes[id]||''};const result=await request<DeliveryReport&{output_filename:string}>(`/api/local/jobs/${job.id}/delivery-fix`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({filename:file.filename,rule_id,decisions:human})});setReport(result);setFixNote(`Novo arquivo medido: ${result.output_filename}. O original continua disponível.`); }
    catch(e){setFixNote((e as Error).message);}
    finally{setBusy(false);}
  };
  return <div class="delivery-check">
    <button class="secondary" type="button" disabled={busy} onClick={run}>{busy?'Verificando arquivo…':report?'Verificar novamente':'Verificar entrega'}</button>
    {report && <div class="delivery-report">
      <div class={'delivery-verdict '+(report.stale?'indeterminate':report.verdict.toLowerCase())}>{report.stale?'INDETERMINADO':report.verdict==='APPROVED'?'APROVADO':report.verdict==='REJECTED'?'REPROVADO':'INDETERMINADO'}</div>
      {fixNote && <p class="delivery-fix-note" role="status">{fixNote}</p>}
      <p>{report.message || (report.stale?'O arquivo mudou depois da medição. Verifique novamente.':`Medição vinculada ao SHA-256 ${report.sha256.slice(0,16)}…`)}</p>
      {report.measurements?.audio && <p>Áudio: {report.measurements.audio.integrated_lufs ?? 'sem medida'} LUFS · LRA {report.measurements.audio.lra_lu ?? 'sem medida'} LU · pico {report.measurements.audio.true_peak_dbtp ?? 'sem medida'} dBTP</p>}
      <div class="delivery-rules">{report.rules.map(rule=><article class={'delivery-rule '+rule.status.toLowerCase()}>
        <strong>{ruleTitle[rule.id]||rule.id} · {rule.status==='APPROVED'?'APROVADO':rule.status==='REJECTED'?'REPROVADO':'INDETERMINADO'}</strong>
        <span>Medido: {typeof rule.measured==='object'?JSON.stringify(rule.measured):String(rule.measured)} · Alvo: {String(rule.target)} · tolerância: {String(rule.tolerance)}</span>
        {rule.why && <span>{rule.why}</span>}{rule.status!=='APPROVED'&&<><span>Como medir: {rule.measurement_command}</span><button class="text-button" type="button" onClick={()=>void copy(rule.measurement_command)}>Copiar comando de medição</button><span>Como corrigir: {rule.fix}</span><code>{rule.command}</code>
          {(rule.id==='audio.loudness'||rule.id==='short.duration')&&rule.status==='REJECTED'&&<button type="button" disabled={busy} onClick={()=>fix(rule.id)}>{rule.id==='audio.loudness'?'Corrigir volume e medir novamente':`Cortar até ${rule.target}s e medir novamente`}</button>}
          <button class="text-button" type="button" onClick={()=>void copy(rule.command)}>Copiar comando de correção</button></>}
      </article>)}</div>
      {report.rules.some(r=>r.status==='INDETERMINATE') && <div class="delivery-human"><b>Registre as revisões humanas deste arquivo</b>
        {(['rights.human','content_id.human','editorial.human'] as const).map(id=><label><span><input type="checkbox" checked={!!decisions[id]} onChange={e=>setDecisions({...decisions,[id]:e.currentTarget.checked})}/> {ruleTitle[id]} revisado</span>
          <input value={notes[id]||''} placeholder="O que foi verificado? (mínimo 12 caracteres)" onInput={e=>setNotes({...notes,[id]:e.currentTarget.value})}/></label>)}
        <button type="button" disabled={busy} onClick={run}>Registrar e medir novamente</button>
      </div>}
    </div>}
  </div>;
}

function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [inputs, setInputs] = useState<Input[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [spec, setSpec] = useState<Spec>(defaults);
  const [selected, setSelected] = useState<'music' | 'short' | 'long' | 'combined'>('music');
  const [quote, setQuote] = useState<Quote | null>(null);
  const [key, setKey] = useState('');
  const [model, setModel] = useState('google/lyria-3-pro-preview');
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [page, setPage] = useState<'today'|'channel'|'growth'|'workshop'|'settings'>('today');
  const [feedback, setFeedback] = useState<Record<string,string>>({});

  const refresh = async () => {
    try {
      const [h, i, j] = await Promise.all([
        request<Health>('/api/local/health'), request<{inputs:Input[]}>('/api/local/inputs'),
        request<{jobs:Job[]}>('/api/local/jobs'),
      ]);
      setHealth(h); setInputs(i.inputs); setJobs(j.jobs);
      setError(previous => /Não consegui acessar o estúdio|O estúdio interrompeu a conexão/.test(previous) ? '' : previous);
    } catch (e) { setError((e as Error).message); }
  };
  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 2500);
    return () => window.clearInterval(timer);
  }, []);
  useEffect(() => { if (health?.model) setModel(health.model); }, [health?.model]);
  const change = <K extends keyof Spec>(field: K, value: Spec[K]) => {
    setSpec(previous => ({ ...previous, [field]: value }));
    setQuote(null); setConfirmed(false); setError('');
  };
  const select = (kind: typeof selected) => {
    setSelected(kind);
    setSpec(previous => ({ ...previous, outputs: kind === 'combined' ? ['music', 'long', 'short'] : [kind],
      seconds: kind === 'short' ? 30 : kind === 'music' ? 120 : 1800,
      short_start: 0, short_seconds: 30 }));
    setQuote(null); setConfirmed(false); setError('');
  };
  const submit = async (action: () => Promise<void>) => {
    setBusy(true); setError(''); setNotice('');
    try { await action(); } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };
  const upload = (kind: string, file?: File) => {
    if (!file) return;
    void submit(async () => {
      const data = new FormData(); data.append('kind', kind); data.append('file', file);
      const result = await request<Input>('/api/local/upload', { method: 'POST', body: data });
      await refresh();
      change(kind === 'audio' ? 'audio_id' : 'visual_id', result.id);
      setNotice(result.name + ' pronto para usar.');
    });
  };
  const estimate = () => void submit(async () => {
    const result = await request<Quote>('/api/local/quote', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(spec),
    });
    setQuote(result); setConfirmed(false); setNotice('Confira os detalhes e inicie a produção.');
  });
  const create = () => void submit(async () => {
    if (!quote) return;
    const result = await request<Job>('/api/local/jobs', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ ...spec, request_id: crypto.randomUUID(),
        quote_sha256: quote.spec_sha256, confirm_cost: confirmed, max_usd: quote.estimated_usd }),
    });
    setQuote(null); setConfirmed(false);
    setNotice('Produção ' + result.title + ' iniciada. O progresso aparece abaixo.');
    await refresh();
  });
  const saveKey = () => void submit(async () => {
    await request('/api/local/settings', { method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ key, model }) });
    setKey(''); setQuote(null); await refresh();
    setNotice('Configuração salva neste Mac.');
  });
  const saveFeedback = (job: Job) => void submit(async () => {
    await request(`/api/local/jobs/${job.id}/feedback`, {method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({feedback:feedback[job.id] ?? job.editorial_feedback ?? ''})});
    await refresh(); setNotice('Aprendizado salvo neste Mac para produções de tema relacionado.');
  });

  const needsVisual = selected !== 'music';
  const durationOptions: [number,string][] = selected === 'short' ?
    [[30,'30 segundos'],[60,'1 minuto'],[120,'2 minutos'],[180,'3 minutos']] :
    [[30,'30 segundos'],[120,'2 minutos'],[1800,'30 minutos'],[3600,'1 hora'],[4920,'1 hora e 22 minutos']];
  const offeredDuration = durationOptions.some(([value]) => value === spec.seconds);
  const activeStep = !jobs.length ? 0 : jobs[0].status === 'COMPLETED' ? 3 : 1;
  return <div class="local-shell">
    <header class="local-header"><div><span class="eyebrow">LO-FI VIBE CODING · ESTÚDIO LOCAL</span>
      <h1>Da ideia ao arquivo final.</h1><p>Escolha o formato, descreva sua ideia e acompanhe a criação. Enviar arquivos é opcional.</p></div>
      <div class="status">{health?.ffmpeg && health?.ffprobe ? <span class="status-ok">● Pronto neste Mac</span>
        : <span class="status-error">● FFmpeg ausente. Reinicie o estúdio pelo inicializador.</span>}<small>Arquivos em {health?.containerized ? health.host_outputs : health?.data_dir || 'local-data'}</small></div>
    </header>
    <main>
      {error && <div class="message error" role="alert">{error}</div>}
      {notice && <div class="message" role="status">{notice}</div>}
      <nav class="local-nav" aria-label="Navegação principal">
        {([['today','Hoje'],['channel','Canal'],['growth','Crescer'],['workshop','Oficina'],['settings','Configurações']] as const).map(([id,label]) =>
          <button type="button" class={page === id ? 'active' : ''} aria-current={page === id ? 'page' : undefined}
            onClick={() => setPage(id)}>{label}</button>)}
      </nav>
      {page === 'settings' && <section class="pane local-settings">
        <span class="eyebrow">ESTE MAC</span><h2>Configurações</h2>
        <p>A chave OpenRouter e o modelo usados para gerar música e imagens ficam salvos nesta instalação.</p>
        <div class="fields">
          <label class="field full">Chave OpenRouter<input type="password" value={key} autoComplete="new-password"
            placeholder={health?.key_configured ? 'Chave salva · deixe vazio para manter ou cole outra para substituir' : 'Cole sua chave OpenRouter'}
            onInput={e=>setKey(e.currentTarget.value)} />
            <small>A chave nunca é exibida depois de salva. Arquivo local: local-data/settings.json</small></label>
          <label class="field">Modelo para geração<select value={model} onChange={e=>setModel(e.currentTarget.value)}>
            {health?.models.map(item=><option value={item.id}>{item.name} · US$ {item.usd_per_track} por faixa</option>)}
          </select></label>
          <div class={'settings-status '+(health?.key_configured?'configured':'missing')} role="status">{health?.key_configured ? 'Chave configurada neste Mac' : 'Nenhuma chave configurada'}</div>
        </div>
        <button type="button" disabled={busy||(!key.trim()&&model===health?.model)} onClick={saveKey}>Salvar configurações</button>
        {!health?.key_configured && <small>Sem chave, você ainda pode montar vídeos usando seus próprios arquivos.</small>}
      </section>}
      {page === 'today' && <section class="today-intro"><div><span class="eyebrow">SUA ESTEIRA DE HOJE</span><h2>O que vamos preparar para publicar hoje?</h2>
        <p>Escolha o formato, dê um nome e acompanhe a produção até o arquivo pronto.</p></div>
        <div class="step-track" aria-label="Etapas da produção">{['Planejar','Produzir','Conferir','Arquivo pronto'].map((label,index) =>
          <span class={index === activeStep ? 'current' : index < activeStep ? 'done' : ''}>{index + 1} · {label}</span>)}</div>
        {!health?.key_configured && <small class="local-hint">Dica local: envie um arquivo de áudio para produzir sem configurar uma chave paga.</small>}
      </section>}
      {(page === 'today' || page === 'workshop') && <>
        {page === 'workshop' && <section class="today-intro"><span class="eyebrow">MODO AVANÇADO</span><h2>Oficina</h2><p>Controles detalhados para quem quer ajustar cada parte da produção.</p></section>}
        <section class="pane"><div class="section-label">01 · FORMATO</div>
          <div class="choices">
            {([['music','Música','Somente áudio'], ['short','Short','Vídeo vertical'],
              ['long','Vídeo longo','Imagem ou vídeo com música'], ['combined','Combinado','Música, vídeo longo e short']] as const)
              .map(([value,title,caption]) => <button key={value} type="button"
                class={'choice ' + (selected === value ? 'selected' : '')} onClick={() => select(value)}
                aria-pressed={selected === value}><span class="choice-symbol">{value === 'music' ? '♫' : value === 'short' ? '▯' : value === 'long' ? '▣' : '✦'}</span>
                <strong>{title}</strong><small>{caption}</small></button>)}
          </div>
        </section>
        <section class="pane"><div class="section-label">02 · SUA PRODUÇÃO</div><div class="fields">
          <label class="field">Título<input value={spec.title} maxLength={100} placeholder="Ex. Canção de Natal tranquila"
            onInput={e => change('title', e.currentTarget.value)} /></label>
          <label class="field">Duração<select value={offeredDuration ? String(spec.seconds) : 'custom'}
            onChange={e => change('seconds',Number(e.currentTarget.value) || 300)}>
            {durationOptions.map(([value,label]) => <option value={value}>{label}</option>)}<option value="custom">Outra duração</option></select>
            {!offeredDuration && <input type="number" min="2" max="28800" value={spec.seconds}
              aria-label="Duração personalizada em segundos" onInput={e => change('seconds',Number(e.currentTarget.value))}/>}</label>
        </div>
        {selected === 'music' && spec.audio_mode === 'upload' && <label class="field local-audio-pick">Arquivo de áudio
          <input type="file" accept="audio/*,.m4a,.flac" onChange={e => upload('audio',e.currentTarget.files?.[0])}/>
          <select value={spec.audio_id || ''} onChange={e => change('audio_id',e.currentTarget.value || null)}>
            <option value="">Escolha um áudio salvo neste Mac</option>{inputs.filter(i => i.kind === 'audio').map(i =>
              <option value={i.id}>{i.name} · {Math.round(i.duration || 0)} s</option>)}</select>
          <small>Sem chave ou custo de geração. A trilha precisa cobrir a duração escolhida.</small></label>}
        <details class="advanced-settings" open={page === 'workshop'}><summary>Arquivos e ajustes <small>opcional</small></summary>
          <div class="fields">
            <div class="field full"><span>Trilha sonora</span><div class="radio-row">
              <label><input type="radio" checked={spec.audio_mode === 'upload'} onChange={() => change('audio_mode','upload')}/> Usar arquivo próprio</label>
              <label><input type="radio" checked={spec.audio_mode === 'generate'} onChange={() => change('audio_mode','generate')}/> Gerar música com OpenRouter</label></div></div>
            {spec.audio_mode === 'upload' && selected !== 'music' ? <label class="field full">Envie áudio MP3, WAV, M4A ou FLAC
              <input type="file" accept="audio/*,.m4a,.flac" onChange={e => upload('audio',e.currentTarget.files?.[0])}/>
              <select value={spec.audio_id || ''} onChange={e => change('audio_id',e.currentTarget.value || null)}>
                <option value="">Selecione um áudio enviado</option>{inputs.filter(i => i.kind === 'audio').map(i =>
                  <option value={i.id}>{i.name} · {Math.round(i.duration || 0)} s</option>)}</select>
              <small>O arquivo precisa cobrir a duração escolhida.</small></label>
            : spec.audio_mode === 'generate' ? <div class="field full"><label>Clima e tema (opcional)<input value={spec.theme} placeholder="Ex. Natal acolhedor, neve na janela"
              onInput={e => change('theme',e.currentTarget.value)} /></label>
              <label>Como deve soar? (opcional)<input value={spec.music_brief} placeholder="Ex. Piano suave e sinos discretos"
                onInput={e => change('music_brief',e.currentTarget.value)} /></label>
              <small>Escreva do seu jeito. O harness traduz o pedido para direção musical em inglês e preserva os detalhes citados.</small>
              <small>{health?.key_configured ? 'Geração online configurada.' : 'Para gerar música ou imagem, salve sua chave OpenRouter.'}</small>
            </div> : null}
            {needsVisual && <label class="field full">Imagem ou vídeo de fundo (opcional)<input type="file" accept="image/*,video/*"
              onChange={e => { const f = e.currentTarget.files?.[0]; if(f) upload(f.type.startsWith('image/') ? 'image' : 'video',f); }}/>
              <select value={spec.visual_id || ''} onChange={e => change('visual_id',e.currentTarget.value || null)}>
                <option value="">Selecione imagem ou vídeo</option>{inputs.filter(i => i.kind !== 'audio').map(i =>
                  <option value={i.id}>{i.name} · {i.kind === 'image' ? 'imagem' : Math.round(i.duration || 0) + ' s'}</option>)}</select></label>}
            {(spec.audio_mode === 'generate' || (needsVisual && !spec.visual_id)) && <div class="field full local-settings-callout">
              <p>{health?.key_configured ? 'Geração configurada.' : 'Configure uma chave para gerar música ou imagem.'}</p>
              <button type="button" class="secondary" onClick={()=>setPage('settings')}>Abrir Configurações</button>
            </div>}
            {needsVisual && <label class="field">Qualidade<select value={spec.quality} onChange={e => change('quality',e.currentTarget.value)}>
                <option value="standard">Padrão · HD</option><option value="high">Alta · Full HD</option></select></label>}
            {needsVisual && inputs.find(i => i.id === spec.visual_id)?.kind === 'video' && <label class="field full check"><input type="checkbox" checked={spec.loop_visual}
              onChange={e => change('loop_visual',e.currentTarget.checked)}/> Repetir vídeo de fundo se ele for menor que a produção</label>}
            {spec.outputs.includes('short') && <div class="field"><label>O trecho do Short começa aos<input type="number" min="0" value={spec.short_start} onInput={e => change('short_start',Number(e.currentTarget.value))}/></label>
              <label>Duração do Short em segundos<input type="number" min="2" max={health?.short_limit_seconds || 180} value={spec.short_seconds}
                onInput={e => change('short_seconds',Number(e.currentTarget.value))}/></label></div>}
          </div>
        </details></section>
      </>}
      {page === 'channel' && <section class="pane local-info"><span class="eyebrow">CANAL</span><h2>Qual é a cara deste canal?</h2>
        <p>Este modo Docker trabalha com arquivos locais e não carrega o perfil, identidade visual ou histórico do canal principal.</p>
        <p>Você pode usar um arquivo de áudio e uma imagem/vídeo próprios. A chave OpenRouter fica salva somente neste Mac.</p>
        <button type="button" onClick={() => setPage('today')}>Voltar para Hoje</button></section>}
      {page === 'growth' && <section class="pane local-info"><span class="eyebrow">CRESCER</span><h2>O que está funcionando?</h2>
        <p>Este estúdio local não está conectado às métricas nem à publicação do YouTube. As produções e os arquivos ficam salvos abaixo, neste Mac.</p>
        <p>Para conferir cada Short ou vídeo longo, use “Verificar entrega” no cartão da produção. Nenhum arquivo é enviado ao YouTube.</p>
        <button type="button" onClick={() => setPage('today')}>Nova produção</button></section>}
      {(page === 'today' || page === 'workshop') && <section class="pane action-pane"><div><div class="section-label">03 · REVISE E INICIE</div>
        <p>Confira os arquivos e o custo antes de começar. Você verá o andamento e os resultados nesta tela.</p></div>
        <button type="button" class="secondary" disabled={busy || !spec.title.trim()} onClick={estimate}>Conferir e continuar</button>
        {quote && <div class="quote"><span>{quote.tracks ? quote.tracks + ' composição(ões) estimadas · ' : 'Arquivos locais · '}
          {quote.images ? quote.images + ' imagem estimada · ' : ''}
          {quote.estimated_usd ? 'até US$ ' + quote.estimated_usd.toFixed(2) + ' estimados' : 'sem chamada paga'}</span>
          {quote.estimated_usd > 0 && <label class="check"><input type="checkbox" checked={confirmed}
            onChange={e => setConfirmed(e.currentTarget.checked)}/> Confirmo o custo máximo mostrado</label>}
          <button type="button" disabled={busy || (quote.estimated_usd > 0 && !confirmed)} onClick={create}>Iniciar produção →</button></div>}
      </section>}
      <section class="pane"><div class="section-label">SUAS PRODUÇÕES</div>
        {!jobs.length && <p>As produções aparecem aqui com os arquivos para ouvir e baixar.</p>}
        <div class="job-list">{jobs.map(job => <article class="job" key={job.id}><div class="job-top">
          <div><strong>{job.title}</strong><small>{job.folder}</small></div><span class={'badge ' + job.status.toLowerCase()}>{job.status === 'COMPLETED' ? 'Pronto' : job.status === 'RUNNING' ? 'Produzindo' : job.status === 'QUEUED' ? 'Na fila' : job.status === 'FAILED' ? 'Falhou' : job.status === 'CANCELLED' ? 'Cancelado' : 'Interrompido'}</span></div>
          <p>{job.detail}</p><div class="preview-list">{job.outputs.map(file => file.kind === 'music' ?
            <audio controls preload="none" aria-label={file.filename} src={`/api/local/jobs/${job.id}/files/${encodeURIComponent(file.filename)}?preview=true`}/> :
            <video controls preload="none" aria-label={file.filename} src={`/api/local/jobs/${job.id}/files/${encodeURIComponent(file.filename)}?preview=true`}/>)}</div>
          <div class="file-list">{job.outputs.map(file =>
            <a key={file.filename} href={`/api/local/jobs/${job.id}/files/${encodeURIComponent(file.filename)}`}>
              ↓ Baixar {file.kind === 'music' ? 'música' : file.kind === 'short' ? 'short' : 'vídeo longo'} <small>{file.filename}</small></a>)}
            <a href={`/api/local/jobs/${job.id}/log`}>Ver log</a>
            <button class="text-button" onClick={() => void submit(async () => {
              if (health?.containerized) {
                const folder = `${health.host_outputs}/${job.folder}`;
                try { await navigator.clipboard.writeText(folder); setNotice('Caminho copiado. No Finder, use Ir → Ir para a pasta e cole o caminho.'); }
                catch { setNotice(`No Finder, abra esta pasta: ${folder}`); }
              } else {
                const opened = await request<{detail:string}>(`/api/local/jobs/${job.id}/open-folder`, {method:'POST'});
                setNotice(opened.detail);
              }
            })}>{health?.containerized ? 'Copiar caminho da pasta' : 'Mostrar no Finder'}</button>
            {['QUEUED','RUNNING'].includes(job.status) && <button class="text-button" onClick={() => void submit(async () => {
              await request(`/api/local/jobs/${job.id}/cancel`, {method:'POST'}); await refresh(); })}>Cancelar</button>}
          </div>
          {job.status==='COMPLETED'&&job.outputs.some(file=>file.kind==='music')&&<details class="learning-feedback">
            <summary>{job.editorial_feedback?'Ajustar aprendizado salvo':'Ensinar o estilo desta música'}</summary>
            <p>Registre o que manter ou evitar. Este feedback fica neste Mac e orienta futuras músicas com tema parecido.</p>
            <textarea rows={3} maxLength={1000} value={feedback[job.id] ?? job.editorial_feedback ?? ''}
              placeholder="Ex. O Natal deve ficar sutil; mantenha o ritmo e a textura lo-fi como centro."
              onInput={e=>setFeedback({...feedback,[job.id]:e.currentTarget.value})}/>
            <button type="button" disabled={busy||((feedback[job.id] ?? job.editorial_feedback ?? '').trim().length<8)}
              onClick={()=>saveFeedback(job)}>Salvar aprendizado</button>
            <small>Esse registro não é uma métrica de audiência nem muda o perfil do canal.</small>
          </details>}
          {job.outputs.filter(file=>file.kind==='short'||file.kind==='long').map(file=><div class="delivery-checks" key={file.filename}>
            <div><b>{file.kind==='short'?'Pronto para conferir seu Short':'Pronto para conferir seu vídeo longo'}</b><small>{file.filename}</small></div>
            <DeliveryCheck job={job} file={file}/>
          </div>)}
        </article>)}</div>
      </section>
    </main><footer>Lo-Fi Vibe Coding · Produção local</footer>
  </div>;
}
render(<App />,document.getElementById('app')!);
