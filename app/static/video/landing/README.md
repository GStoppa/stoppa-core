# Vídeos da Landing Page — Stoppa Core

Esta pasta armazena os vídeos em loop silencioso e de demonstração da landing page (`/static/video/landing/`).

## Arquivos Suportados Automaticamente

Basta adicionar qualquer um dos arquivos abaixo nesta pasta que o motor `landing-video.js` fará a detecção automática e ativará a reprodução nativa com pausa inteligente fora da tela (`IntersectionObserver`):

1. `sync-reel.mp4` (ou `.webm`) — Vídeo horizontal `16:9` silencioso em loop exibido na vitrine principal de sincronização.
2. `dispatch-reel.mp4` (ou `.webm`) — Vídeo horizontal `16:9` silencioso em loop para a rotina de expedição e conferência.
3. `demo-overview.mp4` — Vídeo completo de apresentação (`16:9`, até 60 segundos) exibido ao abrir o modal **"Ver em 45s"**.

> **Nota:** Enquanto os arquivos `.mp4` opcionais não estiverem presentes na pasta, o `landing-video.js` executa automaticamente o **Motion Reel Cinematográfico 60 FPS** nativo em alta definição, garantindo visual limpo, fluido e sem telas quebradas em qualquer dispositivo.
