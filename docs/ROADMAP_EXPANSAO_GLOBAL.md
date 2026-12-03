# Roadmap de Evolução Futura: Expansão Global, Deep Search e Inteligência Científica

Este documento consolida as diretrizes arquiteturais planejadas para as próximas evoluções do `academic-metasearch`, mantendo o princípio central do projeto: **o núcleo padrão permanecerá 100% gratuito, aberto e sem exigência de chaves de API**, com recursos avançados acoplados de forma modular e opcional.

---

## 1. Expansão Global por Continentes, Mesorregiões, Microrregiões e Países (Ponto 1)

### 1.1. Três Camadas de Integração

1. **Camada 1 — 100% Abertas e Sem Chave (Padrão):** APIs REST públicas e repositórios universitários `OAI-PMH`.
2. **Camada 2 — Gratuitas com Cadastro (Opcional via `.env`):** `CORE`, `Semantic Scholar`, `BASE`, `DPLA`, `Trove`, `DNB`, `Springer Open` (cotas ampliadas sem custo financeiro).
3. **Camada 3 — Institucionais / Comerciais (Opcional via convênio/CAFe/API Key):** `Scopus`, `Web of Science`, `IEEE Xplore`, `ProQuest`, `JSTOR`, `CNKI`, `Al-Manhal`.

### 1.2. Taxonomia Geográfica em Cascata (Continente -> Mesorregião -> Microrregião -> País)

O catálogo futuro será organizado seguindo recortes geográficos hierárquicos (inspirados no padrão UNSD M49), permitindo selecionar desde um continente inteiro até repositórios de um **país específico** (e, internamente, por esfera/estado/província):

| Continente | Mesorregião | Microrregiões / Recortes Cobertos | Exemplos de Fontes, Bibliotecas e Repositórios | Idiomas |
| :--- | :--- | :--- | :--- | :--- |
| **Américas** | **América do Sul** | Brasil (por UF/Esfera), Cone Sul (AR, CL, UY, PY), Países Andinos (CO, PE, EC, BO, VE) e Guianas | `BDTD`, `Oasisbr`, `LA Referencia`, `SciELO`, `Redalyc`, `CLACSO`, `BVS-LILACS`, Repositórios BR (`UNESP`, `USP`, `UNICAMP`, `IPEA`, `Fiocruz`), `SNRD/CONICET` (AR), `ANID` (CL), `ALICIA` (PE), `RedCol` (CO), `CAPES` *(inst.)* | `pt`, `es`, `en` |
| **Américas** | **América Central** | Istmo Centro-Americano (Costa Rica, Panamá, Guatemala, Honduras, El Salvador, Nicarágua, Belize) | `SIIDCA / CSUCA`, `Latindex`, `SciELO Costa Rica`, `Kérwá / UCR` (CR), `RIDC / UTP` (PA), Repositórios `USAC` (GT) e `UNAH` (HN) | `es`, `en` |
| **Américas** | **Caribe** | Grandes Antilhas (Cuba, Rep. Dominicana, Porto Rico, Jamaica) e Pequenas Antilhas | `SciELO Cuba`, `Redalyc Caribe`, Repositório `UH` (Cuba), `UWI Space` (Caribe Anglófono), `UPR` (Porto Rico) | `es`, `en`, `fr` |
| **Américas** | **América do Norte** | Estados Unidos, Canadá e México | `PubMed/PMC`, `ERIC`, `arXiv`, `bioRxiv/medRxiv`, `Dataverse`, `OpenICPSR`, `DPLA`, `Library of Congress`, `Érudit` (CA), `CONAHCYT / UNAM` (MX), `Semantic Scholar` *(chave)*, `WoS / IEEE / JSTOR / ProQuest` *(inst.)* | `en`, `es`, `fr` |
| **Europa** | **Europa Ocidental & Meridional** | Franco-Benelux, DACH (DE/AT/CH), Ilhas Britânicas e Península Ibérica / Mediterrâneo | `OpenAIRE`, `Europe PMC`, `Zenodo`, `DOAJ`, `HAL` (FR), `DIALNET` (ES), `RCAAP` (PT), `OpenEdition` (FR), `OAPEN/DOAB`, `DNB` (DE, *chave*), `CORE` *(chave)*, `BASE` *(cadastro)*, `IRIS` (IT), `Scopus/Springer` *(inst./chave)* | `en`, `fr`, `es`, `pt`, `de`, `it` |
| **Europa** | **Europa Setentrional (Nórdica & Báltica)** | Escandinávia (SE, NO, DK, FI, IS) e Países Bálticos (EE, LV, LT) | `DiVA` (Suécia/Nórdicos), `NVA / Cristin` (NO), `Finna/Julkari` (FI), `eLABa` (LT), `DART-Europe` | `en`, nórdicos |
| **Europa** | **Europa Central & Oriental** | Grupo Visegrád (PL, CZ, SK, HU), Bálcãs e Espaço Pós-Soviético Europeu (RU, UA, BY) | `CyberLeninka` (RU), `eLibrary/RSCI` (RU, *cadastro*), `Hrčak` (HR), `NUŠL` (CZ), `CeON/RepON` (PL), `OUCI/NRADA` (UA), `CEEOL` *(inst.)* | `ru`, `uk`, `pl`, `cs`, `en` |
| **África** | **Norte da África (Magreb & Nilo)** | Egito, Argélia, Marrocos, Tunísia | `ASJP` (DZ), `CNRST-IMIST` (MA), `EKB` (EG, *cadastro*), `Al-Manhal` *(inst.)* | `ar`, `fr`, `en` |
| **África** | **África Subsaariana** | África Ocidental, Oriental, Central e África Austral (África do Sul, Namíbia, Botsuana) | `AJOL`, Repositórios Sul-Africanos (`UCT`, `Stellenbosch`, `Pretoria`, `CSIR`), `AAU-DATAD`, `Sabinet` *(inst.)* | `en`, `fr`, `pt` |
| **Ásia** | **Ásia Ocidental (Oriente Médio)** | Península Arábica, Levante, Turquia e Irã | `Shamaa`, `Dar Al-Mandumah` *(inst.)*, `DergiPark / TR Dizin` (TR), `SID / Magiran` (IR) | `ar`, `tr`, `fa`, `en` |
| **Ásia** | **Ásia Central** | Cazaquistão, Uzbequistão, Quirguistão, Tajiquistão, Turcomenistão | Repositórios Nacionais `KazNU / NNCSTE` (KZ), `Ziyonet` (UZ) | `ru`, `kk`, `uz`, `en` |
| **Ásia** | **Sul & Sudeste Asiático** | Subcontinente Indiano (IN, PK, BD, LK) e ASEAN (ID, TH, MY, VN, PH, SG) | `Shodhganga INFLIBNET` (Índia), `Garuda / SINTA` (ID), `ThaiJO` (TH), `MyJurnal` (MY), `DR-NTU` (SG) | `en`, `id`, locais |
| **Ásia** | **Leste Asiático** | China, Japão, Coreia do Sul e Taiwan | `J-STAGE` e `CiNii/IRDB` (JP), `KCI/ScienceON/RISS` (KR), `ChinaXiv/CSTR` (CN), `Airiti` (TW), `CNKI/Wanfang` (CN, *inst.*) | `zh`, `ja`, `ko`, `en` |
| **Oceania & Globais** | **Oceania & Organismos Multilaterais** | Austrália, Nova Zelândia, Ilhas do Pacífico e Agências ONU/Globais | `Trove` (AU, *chave*), `NZResearch` (NZ), `APO`, Repositórios AU (`ANU`, `Melbourne`), `UNESCO UNESDOC`, `World Bank OKR`, `WHO IRIS`, `FAO AGRIS` | `en`, `multi` |

### 1.3. Tradução Científica Multilateral (`N × N`) e Projeto Colaborativo Aberto

- **Matriz dinâmica de idiomas (`sl -> [tl_1, tl_2, ...]`):** expansão de `translator.py` para tradução científica bidirecional entre **Português, Inglês, Espanhol, Mandarim (`zh`), Russo (`ru`), Francês, Alemão, Italiano e Árabe**, combinando Wikipédia/Wikidata Conceitual (`lllang`) com comparativo de tradutores públicos.
- **Direcionamento por Mesorregião/País + Idioma Local:** ao selecionar uma região ou país (ex.: Rússia, China, Costa Rica ou Itália), o sistema poderá sugerir buscas paralelas combinando o idioma nativo do pesquisador + Inglês + idioma local das bases selecionadas, sem coleta intrusiva de localização.
- **Arquitetura Aberta para Contribuição Comunitária:** estruturação de um guia de contribuição (`CONTRIBUTING.md`) e catálogos desacoplados por país (`data/regioes/<continente>/<pais>.txt`) para que programadores, bibliotecários e pesquisadores do mundo todo adicionem novos conectores e repositórios locais via *Pull Request* sem alterar o núcleo.

---

## 2. Paginação Configurável (1–5 / PRISMA), Checkpoints Interativos e Semáforo de Carga (Ponto 2)

### 2.1. Profundidade de Busca Configurável com Parada Precoce

- **Níveis de profundidade por query:** escolha entre busca `Rápida` (1 página = 15–25 itens/API), `Equilibrada` (2–3 páginas) e `Ampla / PRISMA` (até 5 páginas por query), sempre respeitando `rate_limit` e Circuit Breaker entre páginas.
- **Parada Precoce (*Early Stopping*):** se uma página retornar menos registros que o limite solicitado (ou apenas duplicatas conhecidas), a paginação dessa query é encerrada imediatamente para evitar requisições ociosas.

### 2.2. Estimador de Tempo, Semáforo Visual Colorido e Retomada Segura

- **Estimador Pré-Execução (*Pre-Flight Estimator*):** antes de iniciar, o motor estima a duração por bloco e total cruzando quantidade de queries (`Q`), delays e latência média das APIs (`A`), profundidade (`P`) e concorrência (`max_workers`).
- **Semáforo de Risco Operacional no Terminal:**
  - **Verde (`< 10 min`):** execução leve e rápida.
  - **Amarelo (`10–30 min`):** execução moderada; alerta para não suspender o computador.
  - **Laranja (`30–60 min`):** *Deep Search*; alerta de risco de instabilidade de rede, `ReadTimeout` (`E03`) e limite `HTTP 429` (`E02`).
  - **Vermelho (`> 1h` ou alto volume):** alerta crítico de carga sugerindo fatiar por blocos rápidos/lentos ou reduzir profundidade em combinações de 3+ termos.
- **Checkpoints Interativos Automáticos:** evolução do `checkpoint_busca.db` atual (que hoje oferece `--retomar` via CLI) para que o próprio assistente interativo detecte automaticamente uma busca interrompida por queda de rede/energia e pergunte se o pesquisador deseja **retomar do ponto exato de parada** ou iniciar do zero.

---

## 3. Coleta OAI-PMH Avançada: Modo Controlado vs. Varredura Exaustiva & Ética (Ponto 3)

Diferente das APIs REST de busca (onde enviamos descritores e o servidor devolve só o que combina), o protocolo **OAI-PMH** funciona como um **catálogo sequencial em lotes ("caixas XML")**: o servidor entrega registros em bloco e cabe ao motor local filtrar por palavras-chave.

### 3.1. Dois Modos Interativos via `resumptionToken`

1. **Modo Amostral Controlado (padrão para múltiplos repositórios):** segue o `resumptionToken` até um limite sugerido de **5 a 10 lotes** (~500 a 1.000 registros por repositório), garantindo ampla cobertura sem travar sessões com muitas instituições.
2. **Modo Exaustivo / Censitário (para fonte específica ou recorte estadual):** opção interativa explícita para varrer **100% do catálogo disponível** (ou quantidade personalizada de lotes) em uma universidade específica (ex.: apenas `REPOSITORIO_UNESP`) ou em um recorte regional focado (ex.: São Paulo), exibindo previamente o Semáforo de duração e exigindo ciência do usuário de que varreduras completas podem levar horas.

### 3.2. Recorte Temporal, Seleção de Coleção e Cache Local

1. **Suporte Temporal Nativo (`from=AAAA-MM-DD` / `until=AAAA-MM-DD`):** solicita ao servidor universitário apenas registros depositados ou atualizados no período escolhido.
2. **Seleção Opcional de Coleção (`ListSets` / `setSpec`):** consulta previamente o índice de coleções/programas do repositório (`verb=ListSets`) para restringir até mesmo uma varredura exaustiva apenas às coleções aderentes (ou varrer o repositório inteiro).
3. **Padrão "Baixar Uma Vez, Filtrar Muitas":** baixa os lotes XML **1 única vez** por sessão em cache local/SQLite e avalia em memória cada query individual com seus termos positivos e `NOT`, preenchendo o eixo real em `Query_Origem` (sem repetir requisições contra a universidade).

### 3.3. Diretrizes Éticas e de Resiliência no Modo Exaustivo

- **Serialização estrita por host (`1 thread` por servidor):** nunca abrir conexões simultâneas contra o mesmo repositório universitário.
- **Polite Delay reforçado e `User-Agent` transparente:** intervalo ampliado entre lotes (`2.0s–3.0s`) com identificação institucional.
- **Checkpoint do `resumptionToken` + respeito a `HTTP 429/503`:** persistência do último token concluído no SQLite para retomar exatamente do lote interrompido e respeito ao cabeçalho `Retry-After`.
- **Conformidade LGPD:** extração estrita de metadados bibliográficos públicos.

---

## 4. Ranqueamento Multi-Estágio Híbrido e Explicável (Ponto 4)

Para lidar com grandes volumes provenientes de múltiplas bases e paginação profunda, o ranqueamento evoluirá para um **funil em 4 camadas**:

1. **BM25F Ponderado por Campo + Cobertura e Proximidade:** pesos diferenciados (`Título 3.0x > Palavras-chave/Tags 2.0x > Resumo 1.0x`), fator de cobertura garantindo que registros com *todos* os conceitos da query fiquem no topo e bônus quando termos ocorrem próximos na mesma frase.
2. **Fusão Semântica Híbrida (*Reciprocal Rank Fusion — RRF*):** combinação do score lexical (BM25F) com similaridade vetorial por embeddings multilíngues locais opcionais, capturando sinônimos conceituais sem perder precisão de siglas exatas.
3. **Sinais Bibliométricos Normalizados por Idade:** uso de citações médias por ano (`cited_by_count / idade_publicacao`, evitando viés contra trabalhos recentes) e indicador leve de completude de metadados/revisão por pares.
4. **Explicabilidade e Auditoria Pós-Entrega (`Score_Explicado`):** registro dos critérios que formaram a pontuação e aba automática de qualidade na planilha alertando cobertura de resumos e possíveis ruídos.

---

## 5. Filtros Multidimensionais: Coleta Enriquecida + Painel Induzido no Output (Ponto 5)

Em vez de aplicar cortes rígidos ("passar a foice") apenas antes de consultar as APIs — o que exigiria reexecutar toda a busca caso o pesquisador mude de recorte —, o fluxo adotará uma **estratégia reversível em dois estágios**:

1. **Captura Enriquecida sem Perda Precoce:** manter o fluxo inicial do terminal limpo e organizado, gravando nos metadados coletados atributos estruturados disponíveis nas APIs (`Tipo_Documento`, `Idioma`, `Citacoes`, `Acesso_Aberto_PDF` via `Unpaywall`, `Pais_Instituicao` e `Grande_Area`).
2. **Aba `Painel_Filtros_Induzidos` no Excel + Fatiamento Local Zero-HTTP:**
   - A planilha `resultados_busca.xlsx` passará a incluir colunas filtráveis estilo Web of Science e uma aba analítica pronta com contagens por **janelas de anos** (último ano, 3, 5, 10 anos), **tipo** (artigo, tese, livro, anais, dataset), **idioma**, **acesso aberto** e **fonte**;
   - A partir do `checkpoint_busca.db`, o pesquisador poderá extrair novos sub-recortes em segundos **sem refazer nenhuma chamada HTTP**.

---

## 6. Assistente de Prosopografia em Dupla Via (Ponto 6)

Construção assistida de redes prosopográficas integrada à arquitetura `DomainProfile` (`src/metasearch/loaders.py`) por dois caminhos complementares:

1. **Via Interativa Passo a Passo dentro da Pesquisa Avançada:**
   - **Etapa 1 (Semente & Núcleo Duro):** busca inicial identificando principais autores por citações acumuladas, frequência e centralidade de coautoria;
   - **Etapa 2 (Pausa & Validação Humana + Lattes/ORCID):** o assistente aguarda o pesquisador validar os nomes (contra homônimos) e importar opcionalmente XML do Currículo Lattes, ORCID e projetos públicos;
   - **Etapa 3 (Taxonomia & Clusters):** extração estatística (TF-IDF / n-gramas) das expressões usadas nos artigos e projetos da rede, agrupamento por clusters temáticos e aprovação do usuário;
   - **Etapa 4 (Expansão *Snowballing* e Varredura Exaustiva):** geração do `DomainProfile` JSON e disparo automático nas bases com citação reversa/futura (*backward/forward snowballing*) e classificação por cluster.
2. **Via Externa (Playbook de Prompts + Importação Direta `--profile`):**
   - Documentação estruturada com sequência pronta de prompts para pesquisadores que preferirem fundamentar e validar sua prosopografia previamente fora da ferramenta (a partir de revisão teórica ou Currículo Lattes), chegando ao motor já com o `perfil_prosopografico.json` pronto para acoplamento imediato.
