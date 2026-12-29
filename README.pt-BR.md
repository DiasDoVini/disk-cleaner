[English](README.md) | **Português (Brasil)**

# Disk Cleaner

> **BETA.** Esta ferramenta está em beta: espere arestas e mudanças. O app nunca apaga nada sozinho, mas as sugestões
> são heurísticas (falsos positivos são possíveis) e os scripts robocopy gerados **movem e apagam pastas** quando você
> os executa. Revise tudo e mantenha backup. Fornecido como está, sem garantia.

App web local para analisar as unidades C: e D:, sugerir o que pode ser excluído e marcar o que deve ser **mantido** antes de formatar o D:.

- Só biblioteca padrão do Python (3.10+). Nada é apagado pelo app: ele apenas registra marcações.
- Iniciar: `start.bat` (ou `py server.py`) → http://127.0.0.1:4567
- Somente Windows (varre letras de unidade e usa Explorer/robocopy).

## Idioma
A interface abre em **inglês** por padrão. Use o seletor de idioma no canto superior direito para trocar para
**Português (BR)**; a escolha fica salva no navegador. Os textos do servidor (títulos e motivos das sugestões,
mensagens de erro, scripts gerados) seguem o mesmo idioma. Para as mensagens do console, defina a variável de
ambiente `DISK_CLEANER_LANG` como `pt-BR` (padrão `en`).

## Abas
- **Visão geral** — uso das unidades, progresso da varredura, espaço por categoria e maiores pastas.
- **Explorar** — navegação por pastas ordenadas por tamanho (duplo clique abre no Explorer).
- **Arquivos** — filtros por unidade, busca, categoria, extensão, tamanho, data e marcação; ordenação por coluna.
- **Sugestões** — dependências/builds regeneráveis, caches, temporários, lixeira, restos do chkdsk, instaladores em Downloads, jogos da Steam, duplicados, arquivos grandes e antigos, e as pastas do D: que provavelmente devem ser mantidas.
- **Plano D:** — o que será mantido (com estimativa compactada e se cabe no C:) e o que será perdido.
- **Distribuição** — define a pasta de destino de cada pasta de origem, mostra o efeito em C: e D: e gera um script robocopy (ensaio por padrão; o app não executa nada).

## Marcações
`Manter` / `Excluir` valem para a pasta e tudo dentro dela; uma marca mais específica tem prioridade.
São salvas em `data/scan.db` e espelhadas em `data/marks.json`. **Exportar plano** gera `data/plan-D.json` e `data/delete-list.json`.

## Segurança
O servidor escuta apenas em `127.0.0.1` e rejeita requisições cujo cabeçalho `Host` não seja o endereço/porta locais
(DNS rebinding) e qualquer POST sem cabeçalho `Origin` igual ao do próprio app (requisições de outros sites).

## Testes
```
py -m unittest discover -s tests
```
