# Produção local no Mac

O estúdio usa a interface Preact e a API FastAPI existentes. A entrada local gera arquivos em `local-data/`, dentro deste repositório. Os motores de mixagem e direção musical do projeto são reaproveitados. A página local aceita imagem ou vídeo enviado por você como visual e arquivo próprio ou Lyria via OpenRouter como trilha.

## Instalar e abrir

1. Instale [Homebrew](https://brew.sh/) se ele ainda não estiver instalado.
2. No Terminal, execute `brew install uv node ffmpeg`.
3. Na pasta do projeto, execute `./scripts/start-local.sh`.
4. Abra `http://127.0.0.1:8765/local/local.html` se o navegador não abrir sozinho.

O primeiro início instala Python 3.12 e as dependências do `requirements.txt`, instala o frontend com `npm ci`, compila a interface e inicia o FastAPI. Mantenha o terminal aberto. Para encerrar, pressione Ctrl+C. Nas próximas vezes use o mesmo comando. `./scripts/start-local.sh --no-browser` inicia sem abrir o navegador. A instalação inicial precisa de conexão à internet.

## Criar arquivos

Selecione **Música**, **Short**, **Vídeo longo** ou **Combinado** na primeira seção. Dê um nome, envie o arquivo de áudio ou escolha gerar com OpenRouter. Para vídeo, envie uma imagem ou um vídeo. Escolha a duração em segundos. O short pode começar em um ponto da produção e pode durar de 2 a 180 segundos. Uma imagem permanece durante todo o vídeo. Se usar um vídeo de fundo curto, marque **Repetir vídeo de fundo**.

Clique em **Verificar produção**. Quando usar geração por OpenRouter, confira a estimativa e marque a confirmação de custo antes de clicar em **Iniciar produção**. Para configurar a chave, selecione **Gerar música com OpenRouter**, cole a chave e clique em **Salvar chave**. A chave é salva apenas em `local-data/settings.json`, com permissão de leitura restrita ao usuário, ou pode ser passada com a variável `OPENROUTER_API_KEY`. O modelo padrão é `google/lyria-3-pro-preview`; os modelos são os mesmos da allowlist já existente. Uma geração musical pode ter custo. O estúdio faz uma tentativa por composição e preserva arquivos recebidos quando uma chamada interrompe.

O progresso, as falhas, os links para baixar e o log de cada produção aparecem na página. Arquivos de entrada ficam em `local-data/inputs/`. Entregas ficam em `local-data/outputs/AAAA-MM-DD_nome_identificador/`, com `musica_*.mp3`, `short_*.mp4`, `video-longo_*.mp4` e `producao.json`. Logs ficam em `local-data/logs/`. Produções interrompidas por um fechamento do programa são identificadas na próxima abertura. Originais recebidos permanecem disponíveis.

Uma música enviada precisa cobrir toda a duração escolhida. A geração pelo modelo depende de conexão à internet, chave com crédito disponível e aprovação da estimativa. A duração das faixas geradas pode variar e, se a soma for insuficiente, os originais são preservados e a produção recebe um erro claro. Um vídeo longo com música enviada pode ter até oito horas. Os arquivos entregues precisam de sua revisão visual e auditiva antes de publicar.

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

Para testar geração nova, selecione OpenRouter em Música, informe tema e direção musical, salve a chave, clique em Verificar produção, confirme a estimativa e inicie. Uma composição real precisa de conexão e pode ser cobrada.

Se algo falhar, consulte a mensagem do trabalho e o link **Ver log**. O log do servidor fica em `local-data/logs/studio.log`. FFmpeg ausente, arquivo vazio, mídia ilegível, duração curta, falta de espaço e chave ausente são apontados na interface.
