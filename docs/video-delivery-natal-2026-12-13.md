# Entrega Natal Lo-Fi 1h21 — registro para melhorias posteriores

**Estado deste registro: produção em andamento.** Atualizar decisões, arquivo entregue, verificações e custo final ao concluir o vídeo. Os itens da fase posterior são backlog registrado e ainda não foram implementados.

Pedido: concluir o vídeo usando o harness, reaproveitar áudio e identidade aprovados; melhorias amplas após a entrega. Limite encontrado no harness: US$10; saldo contabilizado antes desta operação: US$0,56.

## Ocorrências confirmadas

1. **Acesso operacional:** requisição sem autenticação retornava401; isso foi tratado antes como impedimento total. A API administrativa com as credenciais locais já configuradas permite operar normalmente. Melhorar indicação de sessão e documentação de operação.
2. **Fallback confundido com entrega:** MP4 anterior de81min repetia visual-loop-natal-10s, sem as seis inserções planejadas. Separar claramente rascunho, loop base, render com inserções e entrega aprovada na tela.
3. **Worker sem pasta gravável:** Docker rootfs somente leitura e sem volume /cache; mkdir derrubava o worker antes do tratamento de erro. /tmp192MB também não comporta render longo. Foi criado volume persistente lofi-workshop-local-render-scratch, UID10002, mantendo rootfs somente leitura. Override operacional: /tmp/lofi-render-scratch.yaml. Incorporar isso à configuração permanente depois.
4. **Avaliação visual rejeita formato válido:**33 quadros amostrados em8s, schema aceitava até12 citações. Correção mínima12→49, mantendo limites de índices, vereditos, confiança e custos. PR119: https://github.com/arturconrado/lofi-studio-os/pull/119 . Os 4 testes focais passaram. A validação completa da correção também passou: 451 testes backend contra PostgreSQL descartável, 51 testes frontend, TypeScript e build; bundle versionado sem divergência.
5. **Erro de avaliação pouco transparente:** falha de parser virava UNCERTAIN apesar de custo real conhecido; resposta original não era preservada. Adicionar diagnóstico legível e guardar retorno com proveniência, evitando repetição paga por erro local. Uma resposta capturada foi revalidada sem nova cobrança; três avaliações com retorno perdido receberam uma reavaliação controlada, auditada e com orçamento verificado. Sem repetição automática ilimitada.
6. **Recuperação do render:** inspeção encontrou limpeza de chunks/checkpoints no finally mesmo em erro tratado; retry pode reencodar tudo. Guardar checkpoints válidos e limpar apenas após entrega ou cancelamento explícito.
7. **Identidade:** master natalino antigo encontrado tem outra personagem/cenário; não foi usado como substituto. Novos clipes usam base selecionada1a3f8269 e referência aprovada5905a81e.
8. **Revisão visual independente:** base e cinco inserções mantêm personagem, gato, caneca, cenário e estilo. IA bloqueou inserção do gato por contato da pata pouco claro; não declarar esse trecho aprovado sem resolver ou retirar da montagem.

## Estado e rastreabilidade

- Projeto:6ff8fd2a-0f91-4d7b-98d9-b6b79796e3c9.
- Áudio reutilizado:6adc999d-924e-47ae-b1a0-1f76ff3308a7, SHA2565d79773ea95d2cac5f71c34843d03b3748c7870894b889bea694c58457b9da6b,4860s.
- Seis inserções geradas via Veo3.1Lite,8s cada,US$0,24 cada (US$1,44 total); sem nova composição de áudio.
- Revisões semânticas e prévias com música em andamento; atualizar este arquivo com decisões e custo final.
- Publicação no YouTube: não realizada.

## Pedidos da jornada para a fase posterior (ainda não implementados nesta entrega)

- Uma única jornada e ponto de entrada para música, short e vídeo longo; eliminar portais e telas redundantes.
- Uma configuração persistente de chaves compartilhada por todos os fluxos; não solicitar novamente a mesma chave em outra tela.
- Mostrar resultado, prévia, arquivo final e localização da pasta na própria jornada, com rascunho/entrega diferenciados.
- Progresso verificável, erro legível e diagnóstico detalhado nos logs; não encerrar em mensagem genérica ou depender de stack trace.
- Estado persistente por etapa, retries limitados, reserva e reconciliação de custo, reaproveitamento de áudio/clipes, retomada sem gastos repetidos.
- Direção musical por IA que transforme intenção em descrição musical e preserve Lo-Fi ao incorporar Natal, Ano Novo ou Carnaval.
- Memória/RAG de feedback e decisões editoriais, respeitando a receita/perfil e direção resolvida já existentes como fonte de verdade.
- Identidade visual consistente, animação percebida, ações coerentes, inserções planejadas, emendas revisadas, trilha completa e entrada de áudio suave antes de rotular pronto.
- Orquestração e agentes existentes visíveis na jornada com estado real e custos; evitar novos serviços/camadas sem necessidade.
- Operação Docker simples e verificável, volumes corretos e verificações de saúde que detectem o worker sem pasta de trabalho gravável.

## Atualizações durante a produção

- Correção única do gato autorizada no teto existente: US$0,24, request3b529f09-25e6-4857-99e5-68d15a7d949e; animação concluída, avaliação em andamento.
- Base, detalhes natalinos, caneca, postura e encerramento passaram pela avaliação semântica com o limite corrigido.
- Preparado derivado do mesmo áudio com fade-in12s e fade-out4s; sem composição paga. Original preservado; proveniência será anexada.
- Guardar retorno do avaliador e diagnóstico permitiu recuperar uma avaliação sem nova chamada paga. As três reavaliações de retorno perdido custaram cerca de US$0,00254 no total.

- Correção do gato passou: task700a867b-ac7c-4efb-ae46-cb316db368fe; nenhuma avaliação bloqueada foi convertida artificialmente em aprovação.
- Trilha derivada final selecionada:1ca319d9-ce5a-43ba-a3db-0b879ccf19b4; SHA256827d73edeac7d5490d2b475b03ea308c05baea76db528b9b0c677844f1ba6a5a. Proveniência em audio-proveniencia.json.
- Sete prévias finais (base+6inserções) solicitadas com o áudio derivado final. Prévia antiga nunca é tratada como aprovação da trilha nova.
