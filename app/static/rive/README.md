# Stoppa Core — Contratos de State Machine para Rive (`.riv`)

A landing page possui suporte nativo e plug-and-play ao runtime oficial `@rive-app/canvas` através de `app/static/js/landing-rive.js`.

Quando qualquer um dos arquivos opcionais abaixo for exportado do editor do **Rive** e salvo nesta pasta (`app/static/rive/`), o adaptador detecta o binário automaticamente via `HEAD`, monta o canvas em alta densidade e conecta os eventos interativos da página sem precisar alterar HTML ou Python:

| Arquivo opcional | Slot na Landing Page | State Machine esperada |
| :--- | :--- | :--- |
| `hub-sync.riv` | `#orbital-3d-anchor` (HUD Orbital dos 6 Canais) | `StoppaStateMachine` |
| `race-lock.riv` | `#race-lock-stage` (Simulador da Última Peça) | `StoppaStateMachine` |
| `rbac-vault.riv` | `#rbac-matrix-preview` (Cofre de Permissões RBAC) | `StoppaStateMachine` |

## Inputs sincronizados automaticamente pelo `stoppaRiveBus`

- `isLightMode` (`Boolean`): atualizado em tempo real sempre que o visitante alterna entre Dark e Light mode.
- `canalAtivo` (`Number`, `0` a `5`): índice em ordem alfabética (`0 = AliExpress`, `1 = Amazon`, `2 = Mercado Livre`, `3 = Shein`, `4 = Shopee`, `5 = TikTok Shop`).
- `dispararVenda` (`Trigger`): acionado ao clicar em **Disparar Venda Simulada**.
- `conflitoTrigger` (`Trigger`): acionado ao testar a disputa simultânea pela última unidade em estoque.
- `cargoAtivo` (`Number`, `0` a `2`): `0 = Proprietário`, `1 = Gerente`, `2 = Operador`.
