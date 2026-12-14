# Roadmap — Disk Cleaner (`disk-cleaner`)

<!-- pm:kanban-note -->
> **Acompanhamento:** o andamento de cada item deste roadmap fica no quadro kanban do mantenedor. Este arquivo é a estratégia; o quadro é o estado.

Auditoria de 2026-12-03, feita sem alterar código, sem commits e sem builds.

## Estado atual

**Protótipo que cumpriu a missão original** (migrar e formatar o D: em 2026-10-14). Prontidão para lançamento
público: **~30%**. Parado desde 2026-10-14.

- App web local: Python só com biblioteca padrão + SQLite; ~3,5 mil linhas (Python, JS, HTML, CSS).
- Abas de análise e marcação (Visão geral, Explorar, Arquivos, Sugestões, Plano D:) e Distribuição.
- **O app só lê o disco.** O `executor.py` (apagava arquivos e formatava o D:, amarrado a este PC) e as abas
  Projeção e Execução saíram em 2026-12-14; o código ficou na tag local `pessoal/executor` (`6734a90`) e
  continua no histórico do git até a revisão do item "Remover referências pessoais".
- A aba Plano D: ainda fala em "compactado para C: e restaurado depois" (fluxo do executor): rever junto com a
  troca do par fixo C:/D:.
- Sem testes, sem CI, sem licença, sem empacotamento.
- `data/scan.db` (~1,4 GB) e o WAL (~0,5 GB) continuam ocupando espaço local (fora do git).

### `main` x `preview-distribuicao`

Mesclados em 2026-12-14 (fast-forward): os dois apontam para `6734a90`, local e no `origin`
(`DiasDoVini/disk-cleaner`, privado). O branch padrão no GitHub é `main`.

## Histórico

| Data | Marco |
|---|---|
| 2026-10-14 | Primeira versão: varredura de C:/D:, sugestões de limpeza e plano de migração do D: |
| 2026-10-14 | Correção de vazamento de memória (pool de conexões SQLite) |
| 2026-10-14 | Aba Projeção (espaço por fase) e executor com elevação + aba Execução |
| 2026-10-14 | Correções do executor: colisão no arquivo de estado, releitura de arquivos ilegíveis, formatação com plano B via diskpart |
| 2026-10-14 | Uso real: limpeza do C:, compactação, verificação, formatação e restauração do D: |
| 2026-10-14 | Etapa "saúde" (SMART, eventos de disco, teste de escrita/leitura) |
| 2026-10-14 | Aba Distribuição (destinos por pasta, preview de espaço, script robocopy) no branch `preview-distribuicao` |
| 2026-12-14 | `preview-distribuicao` mesclado em `main` |
| 2026-12-14 | Executor e abas Projeção/Execução fora da versão pública (preservados na tag `pessoal/executor`) |

Sessões de origem (arquivadas): "Backup projetos e recuperar unidade D" e "Organização de pastas C: e D:"
(plano em `C:\Users\Vini\File distribuition\PLANO-DISTRIBUICAO.md`).

## Para lançar (checklist priorizado)

Posicionamento sugerido: *"analise o disco, marque o que manter e planeje a migração antes de formatar"*.
Só listar ocupação de disco já é bem coberto por WizTree, WinDirStat e TreeSize.

### P0
- [x] Mesclar `preview-distribuicao` em `main` (fast-forward) e enviar.
- [x] **Decidir o destino do executor.** Decidido: `executor.py` e as abas Execução/Projeção saem da versão
      pública e ficam na tag `pessoal/executor`.

### P1 — bloqueia publicar
- [ ] Remover referências pessoais: `C:\Users\...\Backup` em `rules.py`, `terravania-*` em `D_DISPOSABLE`;
      revisar o histórico do git (o `executor.py` antigo, com `AssetForge`/`Imagens`/"Disco 2", ainda está nele).
- [ ] Trocar o par fixo C:/D: por detecção das unidades (regra "D: — manter", aba Plano D:, filtros e botões).
- [ ] Endurecer o servidor local: validar o cabeçalho `Host` (DNS rebinding exporia a lista de arquivos nos
      GET) e exigir `Origin` ou token nos POST (hoje POST sem `Origin` é aceito).
- [ ] Revisar o gerador de robocopy: caminhos com caracteres especiais do `cmd`; o modo real usa `/MOVE`.
- [ ] Testes (pytest) para `categories`, `rules`, `distribution`, `scanner` em árvore temporária.
- [ ] Licença (recomendação: MIT) e aviso de "sem garantia" sobre scripts e exclusões.
- [ ] README em inglês + `README.pt-BR.md`, com capturas feitas sobre um disco de demonstração.
- [ ] Interface em inglês com opção pt-BR.

### P2 — distribuição
- [ ] Escolher nome próprio ("Disk Cleaner" é genérico demais para winget, Scoop e busca).
- [ ] Empacotar: executável (PyInstaller ou zipapp + Python embutido) e/ou pacote `pipx`.
- [ ] Guardar `data/` em `%LOCALAPPDATA%` em vez da pasta do programa; apagar o banco antigo (com confirmação).
- [ ] CI no GitHub Actions (Windows) com testes e release do executável.
- [ ] Assinatura de código (SignPath Foundation): limpadores de disco não assinados atraem alerta de antivírus.

### P3
- [ ] Bucket Scoop e manifesto winget.
- [ ] `CHANGELOG` e templates de issue.

## Canais de lançamento

1. **GitHub Releases** — base para os demais.
2. **Scoop** (bucket próprio, depois `extras`) — público técnico, entrada simples.
3. **winget** — alcance no Windows; exige instalador ou portátil com URL estável.
4. **Reddit** — r/DataHoarder, r/software, r/Windows11, r/Python.
5. **PyPI (pipx)** — opcional, para quem já tem Python.
6. **Product Hunt** — só se a UI e o diferencial estiverem polidos.

## Idiomas

- Atual: pt-BR.
- Recomendado: **en** (principal) e **pt-BR**. Outros só se houver demanda.

## Refatoração para inglês

**Tamanho: M.** Identificadores são quase todos em inglês, com exceções (`phase_limpar_c`, fases `preparar`,
`compactar`, `formatar`, `restaurar`, `saude`, status `estoura`/`apertado`, arquivos `plano-D.json`,
`excluir.json`, `saude-ssd.json`, `iniciar.bat`, branch `preview-distribuicao`). Mais de 300 linhas com acentos
em comentários, docstrings, mensagens de console, textos das regras e da interface; README e commits em pt-BR.
Tirar o executor da versão pública reduz bastante o volume (cerca de 40% das linhas com acento estão nele).

## Manutenção pós-lançamento

- Baixa: sem dependências de terceiros. Atenção a versões novas do Python e a cmdlets de disco do Windows.
- Revisar as regras de "seguro excluir" a cada relato; um falso positivo é o pior bug possível.
- Triagem de issues mensal; release só com testes verdes.
- Se a decisão for mantê-lo como ferramenta pessoal: deixar o repositório privado, mesclar o branch e apagar
  `data/scan.db*`.
