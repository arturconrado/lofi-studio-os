# Produção local no Mac

O estúdio usa a interface Preact e a API FastAPI existentes. A entrada local gera arquivos em `local-data/`, dentro deste repositório. Os motores de mixagem, o harness e a direção musical do projeto são reaproveitados. A imagem ou vídeo enviado é opcional: o OpenRouter pode criar a cena e a música a partir da sua ideia.

## Instalar e abrir

1. Instale o [Docker Desktop para Mac](https://www.docker.com/products/docker-desktop/) e abra o aplicativo.
2. No Terminal, na pasta do projeto, execute `./scripts/start-docker-local.sh`.
3. Aguarde a mensagem **Estúdio pronto**. O navegador abrirá `http://127.0.0.1:8765/local/local.html`.

O primeiro início precisa de internet para baixar as imagens e instalar as dependências dentro do contêiner. O script usa a imagem Docker existente, compila a interface e usa apenas o serviço local; **não** inicia PostgreSQL, Redis, MinIO ou o Compose da VPS. As próximas execuções usam o mesmo comando. O estúdio permanece em segundo plano após fechar o Terminal. Para parar: `docker compose -f compose.local.yaml down`. Para acompanhar erros: `docker compose -f compose.local.yaml logs -f studio`. `./scripts/start-docker-local.sh --no-browser` evita a abertura automática. A opção nativa `./scripts/start-local.sh` continua disponível para quem prefere instalar Python, Node e FFmpeg no Mac.

## Caminho da tela Hoje

O estúdio abre em **Hoje**, com a sequência planejar → produzir → conferir → arquivo pronto. Para uma música local, preencha título e duração, escolha o áudio e clique em **Conferir e continuar** e **Iniciar produção**. O modo inicia com arquivo próprio para funcionar sem chave e sem custo de geração; opções de geração, vídeo, qualidade e recorte ficam recolhidas em **Arquivos e ajustes**. **Oficina** mantém todos os ajustes visíveis. As áreas **Canal** e **Crescer** explicam os limites desta edição Docker: ela não carrega identidade/métricas do canal nem publica no YouTube. O progresso e a fila de trabalhos continuam disponíveis após atualizar a página.

## Criar arquivos

Na tela **Hoje**, selecione **Música**, **Short**, **Vídeo longo** ou **Combinado**. Dê um título e escolha gerar com OpenRouter em **Arquivos e ajustes** ou usar seus arquivos. Uma imagem ou vídeo de fundo é opcional: sem arquivo, o harness planeja uma cena e o modelo visual do OpenRouter gera uma imagem original, que o FFmpeg transforma em vídeo localmente. Informe o tema para orientar a cena; em temas de Natal, a direção mantém o lo-fi como identidade principal e deixa sinos distantes como detalhe, sem celesta ou arranjo orquestral. A duração sugere opções em segundos, minutos e horas, com ajuste livre se desejar. O short começa no início e dura 30 segundos por padrão; **Arquivos e ajustes** permite mudar o início e a duração até o limite indicado na tela. Uma imagem permanece durante todo o vídeo. Se usar um vídeo de fundo curto, marque **Repetir vídeo de fundo**.

Ao terminar uma produção com música, use **Ensinar o estilo desta música** no cartão para registrar o que manter ou evitar. O feedback fica em `local-data/editorial-learnings.json`, associado à produção, e é recuperado por correspondência de tema em futuras músicas. Ele não vira métrica de audiência nem altera o perfil do canal. Observações auditivas de referências e princípios humanos revisados também entram no RAG quando disponíveis.

Para conectar essa memória do canal no Docker, defina `LOFI_LOCAL_DATABASE_URL` e `LOFI_CHANNEL_ID` no terminal antes de iniciar. Se o PostgreSQL estiver no Mac, use `host.docker.internal` no endereço do banco. Sem esses dados, o harness usa o feedback local salvo e o tema atual, registrando `sem_dados_do_canal` no manifesto; não inventa referências. Uma configuração RAG incorreta é apontada antes de enviar geração paga. A cena gerada neste fluxo é uma imagem estática; não há animação de personagens.

Para configurar o OpenRouter, abra a aba **Configurações**, cole a chave, escolha o modelo e clique em **Salvar configurações**. A chave é guardada em `local-data/settings.json` com permissão `0600`; ela nunca é devolvida à interface. O campo fica vazio após salvar: vazio mantém a chave atual, e colar outra a substitui. Uma chave fornecida apenas por `OPENROUTER_API_KEY` continua na variável de ambiente e não é copiada para o arquivo. A pasta `local-data/` é um volume Docker, então a configuração permanece entre reinicializações do contêiner. O modelo padrão é `google/lyria-3-pro-preview`; os modelos vêm da allowlist existente.

Depois, em **Hoje → Arquivos e ajustes**, escolha **Gerar música com OpenRouter**. No campo **Como deve soar?**, escreva em português ou outro idioma comum; a habilidade musical prepara a direção em inglês e preserva detalhes citados como BPM, tonalidade, instrumentos e voz. A duração escolhida no formulário prevalece. Clique em **Conferir e continuar**, confira a estimativa e marque a confirmação de custo antes de iniciar. O estúdio faz uma tentativa por composição e preserva arquivos recebidos quando uma chamada interrompe.

O progresso, as falhas, os links para baixar, **Copiar caminho da pasta** e o log de cada produção aparecem na página. Para abrir no Finder, use **Ir → Ir para a pasta** e cole o caminho copiado. Arquivos de entrada ficam em `local-data/inputs/`. Entregas ficam em `local-data/outputs/AAAA-MM-DD_nome_identificador/` no Mac, com `musica_*.mp3`, `short_*.mp4`, `video-longo_*.mp4` e `producao.json`. Ao gerar sem mídia, a pasta inclui `cena-original.png`, os pedidos enviados e `direcao-*-harness-rag.json`. Logs ficam em `local-data/logs/`, e logs do contêiner em `docker compose -f compose.local.yaml logs studio`. Produções interrompidas por um fechamento do programa são identificadas na próxima abertura. Originais recebidos permanecem disponíveis.

Uma música enviada precisa cobrir toda a duração escolhida. A geração pelo modelo depende de conexão à internet, chave com crédito disponível e aprovação da estimativa. A duração das faixas geradas pode variar e, se a soma for insuficiente, os originais são preservados e a produção recebe um erro claro. Um vídeo longo com música enviada pode ter até oito horas. Os arquivos entregues precisam de sua revisão visual e auditiva antes de publicar.

## Evidência de E2E local

Em 2026-12-06/07, o fluxo Hoje no Docker recebeu `Jingle Bells` de Kevin MacLeod (CC BY 3.0), repetiu e cortou a faixa para **3.632 s (1 h e 32 s)**, estimou US$ 0 e concluiu `musica_cancao-de-natal-teste-1h32s.mp3` em `local-data/outputs/2026-12-07_cancao-de-natal-teste-1h32s_62991343/`. FFprobe confirmou 3.632 s; o cartão retomou o estado concluído após F5. A pasta contém a atribuição e a alteração feita para o teste. **Este foi um teste de duração e persistência, não uma aprovação de estilo: a gravação tradicional não representa uma faixa Lo-Fi final.** Nenhum upload ao YouTube ou chamada paga foi feito. A tela usa estimativa local de custo; a cota externa não é consultada neste estúdio Docker.

## Conferir uma entrega para YouTube

Depois de produzir um Short ou vídeo longo, clique em **Verificar entrega** no arquivo. O estúdio mede o arquivo com FFprobe e FFmpeg, exibe `APROVADO`, `REPROVADO` ou `INDETERMINADO` e salva o relatório ao lado da produção em `local-data/outputs/…`. O SHA-256 identifica os bytes medidos; se o arquivo for substituído, a tela marca a medição como desatualizada. Atualizar a página mantém o relatório.

As medidas incluem duração, formato, codecs/perfis, resolução, fps, bitrate, frequência/canais de áudio, loudness integrado, LRA, true peak, quadros pretos, silêncios, sincronia A/V e decodificação completa. A interface também mostra o alvo, a tolerância, a correção e um comando copiável. Direitos, Content ID e revisão editorial exigem registro humano. A verificação não consulta o Content ID automaticamente.

Para pendências determinísticas, **Corrigir volume e medir novamente** cria outra saída, preserva o original e remede o resultado. O corte automático só é oferecido para Shorts acima do limite. Silêncio, quadros pretos, codecs e enquadramento pedem edição/revisão manual porque o estúdio não pode decidir sozinho se esses trechos são intencionais.

O rule pack versionado fica em `rules/youtube-2026.1.json`. O limite atual da API para miniaturas é 50 MB; 2 MB continua como meta de tamanho do projeto. O valor de 384 kbps é uma preferência local não bloqueante, pois a documentação do YouTube recomenda AAC-LC em taxas menores. Loudness e true peak são políticas deste projeto, não limites publicados de ingestão do YouTube.

Na página **Produzir**, a estimativa “restam N uploads hoje” usa somente as tentativas registradas por esta instalação e é reiniciada no fuso do Pacífico. O Google não fornece à API Data a contagem completa de consumo do projeto feita por outras ferramentas. Confirme a cota real no Google Cloud Console; o servidor recusa novas produções pagas quando a estimativa local chega a zero.

## Verificar os quatro fluxos

Use uma imagem PNG/JPG e uma música MP3/WAV de pelo menos 60 segundos, ou um vídeo MP4 que já contenha áudio com duração suficiente.

- **Música isolada:** escolha Música, envie áudio, duração 30 segundos, verifique e inicie. Baixe `musica_*.mp3` e escute.
- **Short isolado:** escolha Short, envie a imagem e o áudio, duração total 30 segundos, short começando em 0 e durando 15 segundos. Baixe `short_*.mp4` e confira imagem vertical e som.
- **Vídeo longo isolado:** escolha Vídeo longo, envie imagem e áudio, duração 30 segundos. Baixe `video-longo_*.mp4` e confira imagem horizontal e som.
- **Combinado:** escolha Combinado, envie imagem e áudio, duração 30 segundos, short com 15 segundos. Confira os três arquivos na mesma pasta.

Em Shorts e vídeos longos, abra **Verificar entrega** e confira o resultado depois de baixar ou antes de levar o arquivo a outro fluxo de publicação. O verificador local não envia mídia ao YouTube.

Para testar geração nova, selecione OpenRouter em Música, informe tema e direção musical, salve a chave, clique em Conferir e continuar, confirme a estimativa e inicie. Uma composição real precisa de conexão e pode ser cobrada.

Se algo falhar, consulte a mensagem do trabalho e o link **Ver log**. O log do servidor fica em `local-data/logs/studio.log`. FFmpeg ausente, arquivo vazio, mídia ilegível, duração curta, falta de espaço e chave ausente são apontados na interface.
