# Roteiro do Pitch em Vídeo (6 a 7 minutos) e Mapa de Respostas (`projeto.txt` + PDF)

Este documento organiza, em formato pronto para apresentação oral (4 a 8 minutos), todas as respostas exigidas em `projeto.txt` e na rubrica do projeto final (**Trilha de Pesquisa**).

---

## Mapa Rápido das Perguntas (`projeto.txt`) -> Onde Está no Projeto

| Pergunta do `projeto.txt` | Onde está documentada |
| :--- | :--- |
| O que estou propondo (geral e específico)? | `README.md` (Topo e Seção 1) + `docs/specs/project_spec.md` (Seção 1) |
| Contexto, problema e relevância? | `README.md` (Seção 1) |
| Como o código está organizado? | `README.md` (Seção 4) + `AGENTS.md` (Seção 2) |
| Conceitos de Spec, Harness e Skills feitas? | `docs/specs/project_spec.md`, `AGENTS.md` e `.agents/skills/*/SKILL.md` |
| Dificuldades reais encontradas? | `docs/GUIA_E_CASO_DE_USO.md` (Seção 1) + `tests/test_audit_fixes.py` / `test_bug_fixes.py` |
| Estratégia de qualidade, testes e reprodutibilidade? | `tests/` (`59 passed`), `manifest.yaml`, `requirements.txt`, `README.md` (Seção 6 e 8) |
| Aplicação e caso de uso com resultados? | `docs/GUIA_E_CASO_DE_USO.md` (Seção 2) + demonstração no terminal |
| Aspectos éticos, segurança e abordagem de IA? | `README.md` (Seções 7 e 8) + `AGENTS.md` (Seção 3) + `resilience.py` |

---

## Roteiro Cronometrado para o Vídeo (~6 min 30s — dentro da janela de 4 a 8 min)

### 1. Contexto e Problema — *1 min*
* **Fala-chave:** *"Na pesquisa acadêmica — como em levantamentos e revisões na Unesp — fazer busca bibliográfica exige repetir a mesma pesquisa em dezenas de bases nacionais e internacionais. Cada portal aceita uma sintaxe diferente, tem limite próprio de caracteres, muitos estão em inglês e no final sobram dezenas de planilhas com artigos duplicados."*
* **Solução:** *"Dentro da **Trilha de Pesquisa**, desenvolvi o `academic-metasearch`: um motor federado em Python que consulta **18 fontes científicas 100% abertas e gratuitas** (14 APIs REST + 4 repositórios OAI-PMH como UNESP, IPEA, UNICAMP e DIALNET) sem exigir nenhuma chave de API."*

### 2. Especificação (Spec-Driven Development) — *1 min 30s*
* *Mostrar `docs/specs/project_spec.md` na tela.*
* **Fala-chave:** *"O projeto seguiu Spec-Driven Development antes e durante a evolução do código. Na spec definimos o contrato exato: entrada pelo Construtor Guiado ou `.txt`, processamento concorrente com adaptação por indexador, saída padronizada em 10 colunas (`resultados_busca.xlsx` e `.csv`) e uma tabela explícita de **Casos de Erro `E01` a `E08`**, que conversa diretamente com a seção de diagnóstico gerada no final do `auditoria_apis.log`."*

### 3. Harness (`AGENTS.md` e `.agents/skills/`) — *1 min 30s*
* *Mostrar `AGENTS.md` e a pasta `.agents/skills/`.*
* **Fala-chave:** *"No Harness, o `AGENTS.md` funciona como a constituição do projeto: proíbe chaves pagas, impõe separação entre o núcleo genérico e perfis temáticos (`DomainProfile`), exige conformidade LGPD e obriga que todos os testes sejam offline com mocks. Já as **4 Skills** em `.agents/skills/` funcionam como playbooks operacionais: uma para construir conectores abertos, uma para blindagem anti-bot/auditoria, uma para QA/sincronização da spec e uma para orientar os modos de estratégia científica (focalizado, híbrido PT+EN e completo)."*

### 4. Abordagem de IA (Ferramenta vs. Componente) e Dificuldades Reais — *1 min*
* *Mostrar `README.md` (Seção 7) e `docs/GUIA_E_CASO_DE_USO.md`.*
* **Fala-chave:** *"Importante separar: a IA foi usada como **ferramenta de desenvolvimento** — para estruturar módulos, implementar conectores e depurar erros reais em WSL2. Por exemplo, nos testes reais descobrimos bloqueios Cloudflare no SciELO, API descontinuada no BrCris, timeout em IPv6 no Oasisbr/BDTD e até o corretor tentando trocar a sigla `ETEC` por `etc.`. Cada problema virou uma proteção no código. Já **em execução (runtime)**, o sistema não usa LLM nem treinamento de ML: o ranqueamento usa BM25 lexical determinístico, e apenas a revisão ortográfica/tradução opcional consulta APIs públicas gratuitas sempre com aprovação humana."*

### 5. Qualidade, Testes, Ética e Segurança — *1 min*
* *Mostrar terminal rodando `pytest -v` (`59 passed`) e `resilience.py`.*
* **Fala-chave:** *"Todo o código gerado com apoio de IA passou por revisão técnica e testes reais de campo — inclusive corrigimos divergências de contagem, versão e filtragem `NOT` no lote OAI-PMH durante a auditoria final. Temos **59 testes unitários offline** executados em ~4 segundos sem tocar na internet, garantindo reprodutibilidade. Em ética e segurança: zero segredos no código, coleta apenas de metadados bibliográficos públicos (LGPD), sanitização de logs, rate limit/Circuit Breaker e transparência sobre os limites da busca automatizada."*

### 6. Demonstração Prática (Caso de Uso) — *1 min*
* *Mostrar rapidamente `python main.py` (tela inicial `[ONLINE]`, seleção de fontes, Construtor Guiado preservando `ETEC`, pré-visualização por indexador) e exibir uma planilha `resultados_busca.xlsx` + `auditoria_apis.log` gerados.*
