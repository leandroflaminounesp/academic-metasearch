# Roteiro do Vídeo de Apresentação (cerca de 4 minutos)

Roteiro do pitch do `academic-metasearch` (**Trilha de Pesquisa**), em linguagem simples, passando rapidamente por todos os itens pedidos na proposta. O vídeo usa só três telas: o terminal com a ferramenta funcionando, a página do projeto no GitHub e a planilha de resultados.

**Antes de gravar**

- Terminal aberto na pasta do projeto, com o ambiente ativado.
- Página do projeto no GitHub aberta no navegador.
- Planilha de uma pesquisa já feita aberta no Excel.
- Para a busca do vídeo terminar rápido, use um tema curto e duas bases (por exemplo, `openalex, bdtd`).

**Dica:** se for difícil digitar e falar ao mesmo tempo, grave primeiro a tela e depois grave a narração por cima.

---

### 1. O problema — Contexto (0:00 – 0:35)

**Tela:** terminal; digite `academic-metasearch`.

**Fala:**
> Quem faz pesquisa sabe: para levantar o que já foi publicado sobre um tema, é preciso entrar em várias bases científicas, uma de cada vez. Cada uma tem seu jeito de escrever a busca, os resultados vêm repetidos e, no fim, juntar tudo numa planilha leva horas.
>
> Para resolver isso, criei o academic-metasearch: uma ferramenta que faz a mesma busca, de uma vez só, em até 18 bases científicas abertas e gratuitas.

### 2. Como funciona — Organização (0:35 – 1:25)

**Tela:** terminal; escolha as bases, monte a busca, mostre a pré-visualização e inicie.

**Fala:**
> A ferramenta tem três partes. A primeira é este assistente, que conversa com o pesquisador: escolho as bases e monto a busca passo a passo, sem precisar conhecer a linguagem de cada site. A segunda adapta a busca ao formato de cada base, como aparece aqui na pré-visualização, e consulta todas ao mesmo tempo. A terceira junta os resultados, tira os repetidos, ordena do mais relevante para o menos relevante e entrega uma planilha. Cada pesquisa fica guardada numa pasta própria.

### 3. O planejamento antes do código — Especificação (1:25 – 1:55)

**Tela:** página do projeto no GitHub, enquanto a busca roda (pode rolar devagar pela lista de arquivos).

**Fala:**
> Antes de programar, escrevi uma especificação, que funciona como a planta de uma casa. Ela diz o que a ferramenta recebe, o que faz, o que entrega, quais erros podem acontecer, como uma base fora do ar ou uma busca sem resultados, e o que precisa funcionar para o projeto ser considerado pronto.

### 4. As regras para a IA — Harness (1:55 – 2:30)

**Fala:**
> Usei agentes de inteligência artificial para programar, e eles seguiam um arquivo de regras. Essas regras limitam o que a IA pode fazer: usar só fontes gratuitas e sem senha, não misturar o tema da pesquisa com o motor da ferramenta e proteger dados, com nada de senha no código e só dados públicos das publicações, como pede a LGPD. Também criei sete skills, que são receitas prontas para tarefas que se repetem, como adicionar uma nova base ou escrever testes.

### 5. O papel da IA — Abordagem de IA (2:30 – 2:55)

**Fala:**
> A IA ajudou a planejar, escrever o código, criar os testes e encontrar erros. Mas a ferramenta em si não usa inteligência artificial: não tem chatbot nem modelo treinado, por isso não há base de treino a informar. A ordem de relevância vem de uma fórmula matemática clássica de busca, que dá sempre o mesmo resultado para a mesma pesquisa.

### 6. Como garanti a qualidade — Testes e reprodutibilidade (2:55 – 3:15)

**Tela:** o sinal verde ✓ ao lado do último commit, na página do GitHub.

**Fala:**
> Todo código feito com a IA foi conferido por mim e por 228 testes automáticos, que usam dados inventados e não acessam a internet. A cada atualização, o GitHub roda esses testes sozinho, e o sinal verde mostra que todos passaram. O projeto também traz o passo a passo de instalação, a lista de programas necessários e uma ficha técnica.

### 7. Cuidados — Ética e segurança (3:15 – 3:35)

**Fala:**
> A ferramenta só coleta informações públicas das publicações: título, autores, ano e link. Nem ela nem o projeto guardam dados pessoais ou senhas, e ela respeita o limite de acesso de cada site. O uso de IA está registrado na documentação, junto com o limite da ferramenta: a ordem de relevância ajuda a separar o material, mas não substitui a leitura do pesquisador.

### 8. Resultado — Caso de uso (3:35 – 4:10)

**Tela:** a planilha de resultados.

**Fala:**
> Num caso real, uma pesquisa sobre inovação em defesa consultou 9 bases, com 52 buscas em português e em inglês, em cerca de 12 minutos. Vieram 1.353 resultados; sem os repetidos, ficaram 591 trabalhos, organizados numa planilha como esta. As maiores dificuldades foram sites que bloqueiam robôs, bases que saíram do ar, internet instável e o corretor ortográfico trocando siglas, e tudo isso foi tratado na ferramenta. Obrigado.
