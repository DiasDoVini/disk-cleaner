[English](README.md) | **Português (Brasil)**

# Disk Cleaner

App web local para analisar as unidades C: e D:, sugerir o que pode ser excluído e marcar o que deve ser **mantido** antes de formatar o D:.

- Só biblioteca padrão do Python (3.10+). Nada é apagado pelo app: ele apenas registra marcações.
- Iniciar: `iniciar.bat` (ou `py server.py`) → http://127.0.0.1:4567

## Abas
- **Visão geral** — uso das unidades, progresso da varredura, espaço por categoria e maiores pastas.
- **Explorar** — navegação por pastas ordenadas por tamanho (duplo clique abre no Explorer).
- **Arquivos** — filtros por unidade, busca, categoria, extensão, tamanho, data e marcação; ordenação por coluna.
- **Sugestões** — dependências/builds regeneráveis, caches, temporários, lixeira, restos do chkdsk, instaladores em Downloads, jogos da Steam, duplicados, arquivos grandes e antigos, e as pastas do D: que provavelmente devem ser mantidas.
- **Plano D:** — o que será mantido (com estimativa compactada e se cabe no C:) e o que será perdido.

## Marcações
`Manter` / `Excluir` valem para a pasta e tudo dentro dela; uma marca mais específica tem prioridade.
São salvas em `data/scan.db` e espelhadas em `data/marks.json`. **Exportar plano** gera `data/plano-D.json` e `data/excluir.json`.
