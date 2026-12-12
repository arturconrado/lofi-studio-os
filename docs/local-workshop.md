# Visual Workshop local com Docker

Inicie o Studio e o Visual Workshop com um comando:

```sh
./scripts/start-local.sh --workshop
```

Na primeira execução, o Docker baixa as imagens e cria as credenciais locais. A interface abre em `http://127.0.0.1:18787/studio/criar-video`. O usuário e a senha ficam em `local-data/workshop-admin.txt`; a chave OpenRouter é salva em **Ajustes** e protegida pelo segredo local gerado pelo launcher.

## Criar vídeo com cenas animadas

1. Entre no Studio e abra **Criar vídeo**. Escolha o canal e descreva o cenário e o movimento-base.
2. Gere a imagem inicial e aprove identidade/cenário; gere o clipe-base e confira a animação.
3. Adicione ações e horários de inserção. Para cada trecho, revise a cotação, confirme a geração com IA, assista e aprove o resultado. A montagem fica bloqueada até as cenas e emendas exigidas estarem aprovadas.
4. Em **Áudio final do vídeo**, envie a faixa existente (MP3, WAV, FLAC, OGG ou M4A, até 128 MB), confirme os direitos e aprove-a. A faixa precisa cobrir toda a duração.
5. Selecione a faixa aprovada e monte. O Workshop reutiliza seus bytes, não gera nem reserva outra trilha e registra o hash de origem no relatório. Revise o MP4 completo na interface e baixe-o quando estiver pronto.

As gerações de imagem, vídeo e avaliação semântica continuam sujeitas à cotação, ao limite configurado e à confirmação explícita. O compositor local não substitui a revisão humana e não publica no YouTube.

## Encerrar e retomar

`Ctrl+C` encerra a visualização dos logs, mas preserva os serviços e os volumes. Para parar os serviços:

```sh
docker compose --env-file local-data/workshop.env -f compose.workshop-local.yaml down
```

Os dados persistem em volumes locais do Docker. Para apagar definitivamente banco, fila e mídias locais, use `down -v` depois de baixar os resultados que deseja guardar.

## Diagnóstico

```sh
docker compose --env-file local-data/workshop.env -f compose.workshop-local.yaml ps
docker compose --env-file local-data/workshop.env -f compose.workshop-local.yaml logs studio workshop-worker
```

O launcher não imprime nem inclui a chave OpenRouter no arquivo de ambiente. Configure-a uma vez em **Ajustes**. A senha administrativa e o arquivo de ambiente local são ignorados pelo Git.
