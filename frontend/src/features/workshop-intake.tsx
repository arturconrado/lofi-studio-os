import { useEffect, useState } from 'preact/hooks';
import { post, uuid } from '../lib/api';
import { attempt } from '../lib/toast';
import { useResource } from '../lib/resource';
import { Check, Field } from '../ds/ui';

type Proposal = {
  theme: string; scene: string; scene_motion: string; base_motion: string; rationale: string;
  insertions: { name: string; motion: string; minute: number }[];
};

export function WorkshopIntake({ projectId, revision, disabled, onApply }: {
  projectId: string; revision: number; disabled: boolean; onApply: (proposal: Proposal) => void;
}) {
  const saved = useResource<any>(`/api/creator/workshop/projects/${projectId}/intake-enrichment`, [], [projectId, revision]);
  const [brief, setBrief] = useState('');
  const [requestId, setRequestId] = useState(uuid());
  const [confirmed, setConfirmed] = useState(false);
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [busy, setBusy] = useState(false);
  const prior = saved.data?.task;
  const unresolved = prior && ['QUEUED', 'SUBMITTING', 'RUNNING', 'UNCERTAIN'].includes(prior.status);
  useEffect(() => {
    if (!brief && prior?.proposal && !prior.stale) { setBrief(prior.brief || ''); setProposal(prior.proposal); setRequestId(prior.id); }
    if (prior?.stale) setProposal(null);
  }, [prior?.id, prior?.stale]);
  const enrich = async () => {
    if (!confirmed || !brief.trim() || unresolved) return;
    setBusy(true);
    const result = await attempt(() => post<any>(`/api/creator/workshop/projects/${projectId}/intake-enrichment`, {
      request_id: requestId, revision, brief: brief.trim(), confirm_cost: true,
    }), 'Proposta pronta para revisão; nada foi gerado');
    if (result?.proposal) setProposal(result.proposal);
    else saved.reload();
    setBusy(false);
  };
  return <section class="card stack" aria-label="Descreva seu vídeo">
    <div><h2>Comece pela sua ideia</h2><p class="faint">Escreva em poucas palavras. A IA consulta o perfil desta receita e sugere a cena-base e oito inserções para você revisar. Ela não gera mídia nesta etapa.</p></div>
    <Field label="O que você quer ver no vídeo?" hint="Ex.: Lo-fi de Natal numa janela com neve, clima acolhedor e poucos detalhes festivos.">
      <textarea class="textarea" rows={3} maxLength={800} value={brief} onInput={e => {
        setBrief((e.currentTarget as HTMLTextAreaElement).value); setProposal(null); setConfirmed(false); setRequestId(uuid());
      }} />
    </Field>
    <Check checked={confirmed} onChange={setConfirmed}>Reservar até US$ 0,10 para a sugestão de IA. A proposta não inicia geração de imagem ou vídeo.</Check>
    {prior?.stale && prior.proposal && <p class="notice warn">A proposta anterior pertence a outra versão do projeto e não pode ser aplicada. Revise a ideia para solicitar uma proposta atualizada.</p>}
    {unresolved && <p class="notice warn" role="status">{prior.status === 'UNCERTAIN' ? 'A solicitação anterior ficou sem confirmação. Atualize e confira o histórico antes de pedir outra; o sistema bloqueia nova cobrança enquanto isso.' : 'A solicitação anterior ainda está em andamento. Aguarde o resultado antes de pedir outra.'}</p>}
    <button class="btn secondary" disabled={disabled || busy || unresolved || !confirmed || brief.trim().length < 3} onClick={enrich}>{busy ? 'Preparando proposta…' : 'Enriquecer ideia com IA'}</button>
    {proposal && <div class="card flat stack" aria-label="Proposta de vídeo para revisar">
      <div><h3>Revise a proposta</h3><p><b>Tema:</b> {proposal.theme}</p><p><b>Cena-base:</b> {proposal.scene}</p><p class="faint">{proposal.rationale}</p></div>
      <ol>{proposal.insertions.map(item => {
        const seconds = Math.round(item.minute * 60);
        return <li key={`${item.minute}-${item.name}`}><b>{Math.floor(seconds / 60).toString().padStart(2, '0')}:{(seconds % 60).toString().padStart(2, '0')} · {item.name}</b><br />{item.motion}</li>;
      })}</ol>
      <p class="notice">Ao aplicar, a proposta substitui o tema, a cena e a agenda de inserções atual deste rascunho. Os materiais já gerados são protegidos.</p>
      <button class="btn primary" disabled={disabled} onClick={() => onApply(proposal)}>Usar esta proposta no rascunho</button>
      <p class="faint">Aplicar só altera o rascunho. Salve para atualizar o projeto; cada imagem e animação continua exigindo sua própria revisão e confirmação de custo.</p>
    </div>}
  </section>;
}
