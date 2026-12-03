# Guia Acessível do Projeto: Desafios Reais, Estratégia e Caso de Uso

Este guia traduz as soluções técnicas do `academic-metasearch` para uma linguagem direta e acessível (ideal para pesquisadores de qualquer área e para a apresentação em vídeo de 4 a 8 minutos).

---

## 1. Dificuldades Reais Encontradas (Do Técnico ao Dia a Dia)

| O que aconteceu na prática (visão simples) | Como o projeto resolveu nos bastidores | Onde isso está provado no código |
| :--- | :--- | :--- |
| **1. Portais bloqueando ou fora do ar em testes reais no WSL2:** em verificação prática, `SciELO` retornou bloqueio Cloudflare (403), `BrCris` retornou API descontinuada (404) e `HAL` recusou conexão no WSL2, enquanto algumas páginas devolviam HTML anti-bot com HTTP 200. | Criamos detector automático de HTML anti-bot dentro do *Circuit Breaker* e consolidamos no fluxo padrão as **14 bases REST + 4 repositórios OAI-PMH** confirmados em HTTP 200 (UNESP, IPEA, UNICAMP, DIALNET, etc.), mantendo cobertura equivalente via OpenAlex/Crossref/DOAJ/BDTD/Oasisbr. | `resilience.py` (`registrar_resultado_api`), `connectors/__init__.py` |
| **2. Cada base "fala uma língua" diferente:** umas só aceitam texto simples, outras quebram em URL longa, outras devolvem XML ou resumos fragmentados por posição e caracteres invisíveis que corrompem o Excel. | Criamos um **Adaptador por Indexador** com pré-visualização antes do disparo, conectores específicos por formato, reconstrução de resumos invertidos e sanitização para Excel. | `query_adapter.py`, `scoring.py` (`reconstruir_resumo_openalex`), `storage.py` (`_limpar_dataframe_excel`) |
| **3. Corretor tentando "consertar" siglas brasileiras:** ao revisar acentos em português, o verificador sugeria trocar a sigla `ETEC` por `etc.`. | Protegemos palavras em letras MAIÚSCULAS contra correções automáticas e mantivemos revisão/edição manual linha a linha para o pesquisador. | `translator.py` (`verificar_ortografia_termos`), `tests/test_query_builder_and_translator.py` |
| **4. Redes universitárias no WSL2 e acentos no Windows:** portais como `Oasisbr` e `BDTD` falhavam ou davam timeout em IPv6/rede lenta, além de arquivos `.txt` salvos no padrão ANSI (`cp1252`) do Windows e falhas de sintaxe detectadas na depuração inicial (como um caractere `z` solto e quebra em `config.py`). | O motor força IPv4 (`AF_INET`), usa timeout ampliado (30s) com fallback SSL e retentativa, lê UTF-8/`cp1252` e toda correção virou teste de regressão offline. | `resilience.py` (`requisicao_resiliente`), `loaders.py` (`_ler_texto_seguro`), `tests/test_audit_fixes.py` |
| **5. Auditoria e alinhamento contínuo:** revisão técnica identificou divergências entre documentação antiga (23 fontes) e catálogo ativo atual (18 fontes), além da necessidade de aplicar `NOT` comuns também no lote OAI-PMH e conectar erros do log à Spec (`E01–E08`). | Alinhamos código, `manifest.yaml`, `README.md`, `project_spec.md`, `resilience.py` e adicionamos testes de regressão offline. | `pipeline.py`, `resilience.py`, `docs/specs/project_spec.md`, `tests/test_bug_fixes.py` |

---

## 2. Exemplo de Caso de Uso (Fluxo Completo)

> **Cenário ilustrativo (Pesquisa Acadêmica — Inovação e Encomenda Tecnológica / ETEC):**
1. **Seleção de fontes:** pesquisador executa `python main.py`, confere o badge `[ONLINE]` e seleciona `[2] brasil` ou `oasisbr, bdtd, openalex`.
2. **Espaço isolado:** informa o nome `etec_pesquisa`, criando `pesquisas/etec_pesquisa/` sem tocar em `DESCRITORES_MODELO.txt`.
3. **Construtor Guiado (7 etapas):**
   * Termos: `encomenda tecnologica (ETEC); inovacao; jogos`
   * Aspas no item `1` (`"encomenda tecnologica (ETEC)"`) e exclusão `NOT` no item `3` (`jogos`)
   * Revisão ortográfica sugere `encomenda tecnológica (ETEC)` e `inovação` (**preservando `ETEC`**)
   * Tradução paralela PT + EN sugere `"technological order (ETEC)"` e `innovation` `NOT games`
4. **Pré-visualização por indexador:** antes de executar, confere como a query será adaptada em `openalex` (`OK`), `crossref` (`ADAPTADA` em texto livre com `NOT` local) e `doaj` (`ADAPTADA` compacta).
5. **Resultados em `pesquisas/etec_pesquisa/`:**
   * `resultados_busca.xlsx` e `.csv` com as 10 colunas deduplicadas e ordenadas por `Score_Confianca` e `Ano`;
   * `auditoria_apis.log` com registros por query, totais brutos vs. únicos e diagnóstico `E01–E08` se houver indisponibilidade externa.

*(Ao executar um levantamento real com internet ativa, substitua ou complemente este bloco com os números reais do seu `auditoria_apis.log` e uma amostra de registros da sua planilha `resultados_busca.xlsx`.)*
