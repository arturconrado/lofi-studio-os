import { render } from 'preact';
import { useEffect, useState } from 'preact/hooks';
import './local.css';

type Health = { ffmpeg: boolean; ffprobe: boolean; key_configured: boolean; data_dir: string; models: { id: string; name: string; usd_per_track: string }[] };
type Input = { id: string; name: string; kind: string; duration: number | null };
type Output = { kind: string; filename: string; source: string; bytes: number };
type Job = { id: string; title: string; status: string; detail: string; outputs: Output[]; folder: string; reported_usd: number; reserved_usd: number };
type ResumeQuote = { job_id: string; quote_sha256: string; preserved_tracks: number; needed_calls: number; additional_calls: number; additional_usd: number; uncertain_attempt: boolean };
type Spec = { title: string; outputs: string[]; audio_mode: string; audio_id: string | null; visual_id: string | null; seconds: number; short_start: number; short_seconds: number; loop_visual: boolean; theme: string; music_brief: string; quality: string };
type Quote = { tracks: number; estimated_usd: number; model: string; spec_sha256: string };

const defaults: Spec = { title: '', outputs: ['music'], audio_mode: 'upload', audio_id: null, visual_id: null,
  seconds: 60, short_start: 0, short_seconds: 30, loop_visual: false, theme: '', music_brief: '', quality: 'standard' };

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  const data = await response.json().catch(() => ({ detail: 'O estúdio interrompeu a conexão. Confira o terminal.' }));
  if (!response.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail || data);
    throw new Error(detail);
  }
  return data as T;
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
  const [resume, setResume] = useState<ResumeQuote | null>(null);
  const [resumeConfirmed, setResumeConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  const refresh = async () => {
    try {
      const [h, i, j] = await Promise.all([
        request<Health>('/api/local/health'), request<{inputs:Input[]}>('/api/local/inputs'),
        request<{jobs:Job[]}>('/api/local/jobs'),
      ]);
      setHealth(h); setInputs(i.inputs); setJobs(j.jobs);
    } catch (e) { setError((e as Error).message); }
  };
  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 2500);
    return () => window.clearInterval(timer);
  }, []);
  const change = <K extends keyof Spec>(field: K, value: Spec[K]) => {
    setSpec(previous => ({ ...previous, [field]: value }));
    setQuote(null); setConfirmed(false); setError('');
  };
  const select = (kind: typeof selected) => {
    setSelected(kind);
    change('outputs', kind === 'combined' ? ['music', 'long', 'short'] : [kind]);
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
  const prepareResume = (job: Job) => void submit(async () => {
    const result = await request<ResumeQuote>(`/api/local/jobs/${job.id}/resume-quote`);
    setResume(result); setResumeConfirmed(false);
  });
  const resumeJob = () => void submit(async () => {
    if (!resume) return;
    const result = await request<Job>(`/api/local/jobs/${resume.job_id}/resume`, { method: 'POST',
      headers: {'Content-Type':'application/json'}, body: JSON.stringify({request_id:crypto.randomUUID(),
        quote_sha256:resume.quote_sha256, confirm_cost:resumeConfirmed, max_usd:resume.additional_usd}) });
    setResume(null); setResumeConfirmed(false);
    setNotice('Retomada de ' + result.title + ' iniciada; as composições salvas serão reaproveitadas.');
    await refresh();
  });
  const saveKey = () => void submit(async () => {
    await request('/api/local/settings', { method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ key, model }) });
    setKey(''); setQuote(null); await refresh();
    setNotice('Configuração salva neste Mac.');
  });

  const needsVisual = selected !== 'music';
  return <div class="local-shell">
    <header class="local-header"><div><span class="eyebrow">LO-FI VIBE CODING · ESTÚDIO LOCAL</span>
      <h1>Da ideia ao arquivo final.</h1><p>Escolha o formato, envie seus arquivos e acompanhe a criação em um só lugar.</p></div>
      <div class="status">{health?.ffmpeg && health?.ffprobe ? <span class="status-ok">● Pronto neste Mac</span>
        : <span class="status-error">● Instale o FFmpeg com brew install ffmpeg</span>}<small>Arquivos em {health?.data_dir || 'local-data'}</small></div>
    </header>
    <main>
      {error && <div class="message error" role="alert">{error}</div>}
      {notice && <div class="message" role="status">{notice}</div>}
      <section class="pane"><div class="section-label">01 · O QUE VOCÊ QUER CRIAR?</div>
        <div class="choices">
          {([['music','Música','Trilha de áudio pronta para ouvir'], ['short','Short','Vídeo vertical até 3 minutos'],
            ['long','Vídeo longo','Imagem ou vídeo com música'], ['combined','Combinado','Música, vídeo longo e short']] as const)
            .map(([value,title,caption]) => <button key={value} type="button"
              class={'choice ' + (selected === value ? 'selected' : '')} onClick={() => select(value)}
              aria-pressed={selected === value}><span class="choice-symbol">{value === 'music' ? '♫' : value === 'short' ? '▯' : value === 'long' ? '▣' : '✦'}</span>
              <strong>{title}</strong><small>{caption}</small></button>)}
        </div>
      </section>
      <section class="pane"><div class="section-label">02 · PREPARE OS ARQUIVOS</div>
        <div class="fields">
          <label class="field full">Nome da produção<input value={spec.title} maxLength={100} placeholder="Ex. Noite de Natal no estúdio"
            onInput={e => change('title', e.currentTarget.value)} /></label>
          <div class="field full"><span>Trilha sonora</span><div class="radio-row">
            <label><input type="radio" checked={spec.audio_mode === 'upload'} onChange={() => change('audio_mode','upload')}/> Usar arquivo próprio</label>
            <label><input type="radio" checked={spec.audio_mode === 'generate'} onChange={() => change('audio_mode','generate')}/> Gerar música com OpenRouter</label></div></div>
          {spec.audio_mode === 'upload' ? <label class="field full">Envie áudio MP3, WAV, M4A ou FLAC
            <input type="file" accept="audio/*,.m4a,.flac" onChange={e => upload('audio',e.currentTarget.files?.[0])}/>
            <select value={spec.audio_id || ''} onChange={e => change('audio_id',e.currentTarget.value || null)}>
              <option value="">Selecione um áudio enviado</option>{inputs.filter(i => i.kind === 'audio').map(i =>
                <option value={i.id}>{i.name} · {Math.round(i.duration || 0)} s</option>)}</select>
            <small>Se o vídeo enviado já tiver áudio, você também pode usá-lo como trilha.</small></label>
          : <div class="field full"><label>Clima e tema<input value={spec.theme} placeholder="Ex. Natal acolhedor, neve na janela"
            onInput={e => change('theme',e.currentTarget.value)} /></label>
            <label>Instrumentos e direção<input value={spec.music_brief} placeholder="Ex. Lo-fi 68 BPM, piano suave, baixo quente e sinos discretos"
              onInput={e => change('music_brief',e.currentTarget.value)} /></label>
            <div class="key-row"><input type="password" value={key} autoComplete="off" placeholder={health?.key_configured ? 'Chave configurada · informe apenas para trocar' : 'Cole sua chave OpenRouter'}
              onInput={e => setKey(e.currentTarget.value)} />
              <select value={model} onChange={e => setModel(e.currentTarget.value)}>{health?.models.map(m => <option value={m.id}>{m.name}</option>)}</select>
              <button type="button" class="secondary" disabled={busy} onClick={saveKey}>Salvar chave</button></div>
          </div>}
          {needsVisual && <label class="field full">Imagem ou vídeo de fundo<input type="file" accept="image/*,video/*"
            onChange={e => { const f = e.currentTarget.files?.[0]; if(f) upload(f.type.startsWith('image/') ? 'image' : 'video',f); }}/>
            <select value={spec.visual_id || ''} onChange={e => change('visual_id',e.currentTarget.value || null)}>
              <option value="">Selecione uma imagem ou um vídeo enviado</option>{inputs.filter(i => i.kind !== 'audio').map(i =>
                <option value={i.id}>{i.name} · {i.kind === 'image' ? 'imagem' : Math.round(i.duration || 0) + ' s'}</option>)}</select></label>}
          <label class="field">Duração total em segundos<input type="number" min="2" max="28800" value={spec.seconds}
            onInput={e => change('seconds',Number(e.currentTarget.value))}/></label>
          {needsVisual && <label class="field">Qualidade<select value={spec.quality} onChange={e => change('quality',e.currentTarget.value)}>
              <option value="standard">Padrão · HD</option><option value="high">Alta · Full HD</option></select></label>}
          {needsVisual && <label class="field full check"><input type="checkbox" checked={spec.loop_visual}
            onChange={e => change('loop_visual',e.currentTarget.checked)}/> Repetir vídeo de fundo se ele for menor que a duração</label>}
          {spec.outputs.includes('short') && <><label class="field">Short começa aos (segundos)
            <input type="number" min="0" value={spec.short_start} onInput={e => change('short_start',Number(e.currentTarget.value))}/></label>
            <label class="field">Duração do short (segundos)<input type="number" min="2" max="180" value={spec.short_seconds}
              onInput={e => change('short_seconds',Number(e.currentTarget.value))}/></label></>}
        </div>
      </section>
      <section class="pane action-pane"><div><div class="section-label">03 · REVISE E INICIE</div>
        <p>A prévia verifica arquivos, duração, espaço no disco e mostra o custo antes de chamar o OpenRouter.</p></div>
        <button type="button" class="secondary" disabled={busy || !spec.title.trim()} onClick={estimate}>Verificar produção</button>
        {quote && <div class="quote"><span>{quote.tracks ? quote.tracks + ' composição(ões) estimadas · ' : 'Arquivos locais · '}
          {quote.tracks ? 'até US$ ' + quote.estimated_usd.toFixed(2) + ' estimados' : 'sem chamada paga'}</span>
          {quote.tracks > 0 && <label class="check"><input type="checkbox" checked={confirmed}
            onChange={e => setConfirmed(e.currentTarget.checked)}/> Confirmo o custo máximo mostrado</label>}
          <button type="button" disabled={busy || (quote.tracks > 0 && !confirmed)} onClick={create}>Iniciar produção →</button></div>}
      </section>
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
            {['FAILED','INTERRUPTED'].includes(job.status) && <button class="text-button" disabled={busy} onClick={() => prepareResume(job)}>Ver opções para retomar</button>}
            {['QUEUED','RUNNING'].includes(job.status) && <button class="text-button" onClick={() => void submit(async () => {
              await request(`/api/local/jobs/${job.id}/cancel`, {method:'POST'}); await refresh(); })}>Cancelar</button>}
          </div>{resume?.job_id === job.id && <div class="quote" role="group" aria-label="Retomada da produção">
            <p>{resume.preserved_tracks} composições válidas serão reaproveitadas. Até {resume.needed_calls} novas composições podem ser necessárias. {resume.uncertain_attempt && 'A chamada interrompida pode ter sido cobrada e será pulada; não será repetida.'}</p>
            <p>Custo adicional máximo: US$ {resume.additional_usd.toFixed(2)}{resume.additional_calls ? ` para ${resume.additional_calls} chamada(s) além do teto já autorizado` : ' · dentro do teto já autorizado'}.</p>
            {resume.additional_usd > 0 && <label class="check"><input type="checkbox" checked={resumeConfirmed} onChange={e => setResumeConfirmed(e.currentTarget.checked)}/> Autorizo o custo adicional mostrado</label>}
            <button type="button" disabled={busy || (resume.additional_usd > 0 && !resumeConfirmed)} onClick={resumeJob}>Retomar esta produção</button>
            <button type="button" class="secondary" disabled={busy} onClick={() => {setResume(null);setResumeConfirmed(false);}}>Agora não</button>
          </div>}</article>)}</div>
      </section>
    </main><footer>Lo-Fi Vibe Coding · Produção local</footer>
  </div>;
}
render(<App />,document.getElementById('app')!);
