# 🎲 Tomo AI — RPG AI Assistant (D&D 5e)

> Um aplicativo desktop com Inteligência Artificial que funciona **localmente no seu computador**, sem necessidade de internet após a instalação. Desenvolvido para auxiliar Mestres e Jogadores de *Dungeons & Dragons 5e* (edições 2024/2025).

O Tomo AI funciona como um agente de IA inspirado no conceito do **NotebookLM, voltado para RPG**. Cada conversa começa com um estado limpo, utilizando exclusivamente as fontes fornecidas pelo usuário naquela sessão. Além disso, pode assumir o papel de Mestre em uma aventura ou interpretar um personagem como Jogador.

Projeto desenvolvido para a disciplina **Tópicos Especiais em Inteligência Artificial**, aplicando LLM local, tokenização, embeddings, Transformers, engenharia de prompts, ferramentas determinísticas e RAG com fontes dinâmicas e isoladas por conversa.

---

**Video de funcionamento do projeto**: https://drive.google.com/file/d/152ZoxLYL3EzmMl6eUTr0CmqMNkD1fEqs/view?usp=sharing

## ✨ Funcionalidades

O Tomo AI permite criar e gerenciar múltiplas conversas, armazenadas localmente em um banco de dados SQLite.

As conversas permanecem salvas mesmo após fechar o aplicativo. Cada chat possui sua própria base de conhecimento, fontes isoladas e um modo de funcionamento definido na primeira mensagem.

### 🎭 Modos de funcionamento

| Modo | Descrição | Como ativar |
|---|---|---|
| 🧙 **Assistente** | Responde dúvidas sobre regras e lore, além de criar NPCs, encontros e itens utilizando exclusivamente as fontes indexadas naquela conversa. | `1`, `assistente` ou uma pergunta sobre regras |
| 🗺️ **Mestre** | Conduz uma aventura solo, descreve cenas, solicita testes, controla monstros e combates utilizando rolagens reais em Python. | `2`, `mestre`, `/mestre` ou "seja meu mestre" |
| ⚔️ **Jogador** | Interpreta um personagem com perfil Iniciante, Tático, Roleplay ou Personalizado. O usuário assume o papel de Mestre. | `3`, `jogador`, `/jogador` ou "quero ser o mestre" |

**Importante:** o modo escolhido permanece fixo durante toda a conversa. Para utilizar outro modo, basta iniciar um novo chat.

### Comandos disponíveis

| Comando | Função |
|---|---|
| `/ajuda` | Apresenta as orientações de utilização. |
| `/feedback` | No modo Jogador, encerra a interpretação e permite analisar a condução do Mestre. |

### ⭐ Principais destaques

- **Agente orientado a fontes dinâmicas (estilo NotebookLM):** não possui uma base de conhecimento fixa embutida. Cada conversa mantém sua própria base vetorial no ChromaDB.
- **Barreira anti-alucinação:** perguntas são avaliadas antes de chegar ao modelo. Caso a relevância dos documentos seja insuficiente, a aplicação recusa a consulta.
- **Respostas com referências:** o modo Assistente apresenta os documentos consultados e a contagem de tokens.
- **Memória e reescrita contextual:** perguntas de continuação são reformuladas com base no histórico antes da recuperação de informações.
- **Combate com ferramentas determinísticas:** os dados dos monstros são sorteados em Python, evitando que a IA invente resultados. O estado do combate, incluindo PV e CA, é preservado entre os turnos.
- **Jogador sem metagame:** a IA no modo Jogador não consulta documentos indexados e conhece apenas as informações narradas pelo Mestre.
- **Interface responsiva:** execução do modelo em segundo plano, respostas em streaming, botão para interromper a geração e recuperação de perguntas em caso de erro.

---

## 🤖 Arquitetura de Agente Inteligente

Diferentemente de um chatbot convencional, que utiliza um modelo de linguagem para gerar respostas a partir de seu treinamento prévio, o Tomo AI funciona como um **agente autônomo orientado a tarefas e limitado por políticas de execução**.

O agente realiza quatro operações principais:

1. **Gestão dinâmica e isolada do conhecimento:** recebe documentos, realiza fragmentação (*chunking*), gera embeddings e indexa as fontes em espaços vetoriais separados por conversa.
2. **Roteamento autônomo de intenção (`mode_selection.py` / `controller.py`):** interpreta a primeira mensagem e configura as instruções, a temperatura e o acesso às ferramentas conforme o modo selecionado.
3. **Recuperação contextual e política de recusa (`rag.py` / `policy.py`):** reformula perguntas com base no histórico, consulta somente o índice ativo e bloqueia respostas fora do escopo.
4. **Execução de ferramentas e persistência de estado (`dados.py` / SQLite):** delega operações matemáticas ao Python, mantém o estado dos combates e gerencia o serviço local do Ollama.

---

## 🧠 Conceitos de Inteligência Artificial aplicados

| Conceito | Aplicação no projeto |
|---|---|
| **Tokenização** | O modelo processa informações em tokens e possui uma janela de contexto limitada (`OLLAMA_NUM_CTX`). Cada resposta do Assistente apresenta a quantidade de tokens utilizados no prompt e na resposta. |
| **Embeddings** | Os documentos são transformados em vetores utilizando `paraphrase-multilingual-MiniLM-L12-v2` e armazenados no ChromaDB. As perguntas também são vetorizadas para permitir a busca por similaridade. |
| **Transformer** | O modelo `qwen2.5:3b`, executado pelo Ollama, e o modelo de embeddings utilizam arquiteturas baseadas em Transformers. |
| **Engenharia de Prompt** | Os prompts ficam centralizados em `rpgassistant/services/prompts.py`, definindo papéis, restrições, formatos de saída, exemplos e políticas de recusa. |
| **RAG (Retrieval-Augmented Generation)** | Os documentos são fragmentados, vetorizados e recuperados por similaridade. Os trechos relevantes são utilizados como contexto para a geração das respostas. |

### Fluxo do RAG

```text
Fontes fornecidas pelo usuário
            |
            v
     Fragmentação
       (Chunking)
            |
            v
       Embeddings
            |
            v
   Banco vetorial
       ChromaDB
            |
            v
    Busca semântica
            |
            v
   Barreira de relevância
            |
            v
 Contexto enviado ao LLM
            |
            v
    Geração da resposta
            |
            v
   Resposta com fontes
```

---

## ⚙️ Arquitetura e fluxo de funcionamento

A aplicação é dividida em módulos responsáveis pela interface, controle do agente, modos de operação, recuperação de informações, comunicação com o modelo e armazenamento.

```text
                  JANELA (PySide6)
                         |
                         v
                core/controller.py
                         |
          +--------------+--------------+
          |              |              |
          v              v              v
   mode_selection    policy.py       chats.py
          |              |              |
          +--------------+--------------+
                         |
             +-----------+-----------+
             |           |           |
             v           v           v
        Assistente     Mestre      Jogador
             |           |           |
             v           v           |
          services/rag.py            |
             |                       |
             v                       |
          ChromaDB                   |
                                     |
             services/llm.py         |
                    |                |
                    v                |
                  Ollama             |
                    |                |
                    +----------------+
                         |
                         v
                  Resposta ao usuário

          SQLite: armazenamento dos chats
          Python: ferramentas determinísticas
```

---

## 🛠️ Tecnologias utilizadas

| Tecnologia | Finalidade |
|---|---|
| **Python 3.10+** | Linguagem principal do projeto. |
| **PySide6** | Construção da interface gráfica desktop. |
| **Ollama** | Execução local do modelo de linguagem. |
| **Qwen 2.5 3B** | Modelo de linguagem padrão (`qwen2.5:3b`). |
| **LangChain** | Leitura e fragmentação de documentos. |
| **ChromaDB** | Armazenamento e recuperação de vetores. |
| **Sentence Transformers** | Geração de embeddings. |
| **SQLite** | Persistência de conversas e estados. |

### Modelo de embeddings

```text
sentence-transformers/
paraphrase-multilingual-MiniLM-L12-v2
```

---

## 📁 Estrutura do projeto

```text
tomo-ai/
│
├── main.py
├── instalar.py
├── requirements.txt
├── requirements-lock.txt
├── pyproject.toml
│
├── assets/
│   └── Ícones e recursos visuais
│
├── data/
│   ├── rulebooks/
│   │   ├── core/
│   │   └── suplements/
│   │
│   ├── vectordb/
│   └── chats.db
│
├── rpgassistant/
│   ├── config.py
│   ├── errors.py
│   ├── logs.py
│   ├── ambiente.py
│   ├── diagnostico.py
│   ├── indexar.py
│   ├── calibrar.py
│   ├── avaliar_recuperacao.py
│   │
│   ├── core/
│   │   ├── controller.py
│   │   ├── chats.py
│   │   ├── models.py
│   │   ├── mode_selection.py
│   │   ├── policy.py
│   │   ├── modos.py
│   │   └── historico.py
│   │
│   ├── modes/
│   │   ├── assistente.py
│   │   ├── mestre.py
│   │   └── jogador.py
│   │
│   ├── services/
│   │   ├── llm.py
│   │   ├── rag.py
│   │   ├── prompts.py
│   │   ├── dados.py
│   │   └── ollama_service.py
│   │
│   ├── storage/
│   │   ├── database.py
│   │   └── repository.py
│   │
│   └── ui/
│       └── Interface gráfica, diálogos,
│           threads e temas
│
└── tests/
    └── Testes automatizados
```

### Descrição dos principais módulos

| Arquivo / Diretório | Responsabilidade |
|---|---|
| `main.py` | Inicializa a aplicação. |
| `instalar.py` | Automatiza a instalação do ambiente. |
| `config.py` | Centraliza configurações do sistema. |
| `diagnostico.py` | Verifica o estado da instalação. |
| `indexar.py` | Indexa o acervo global opcional. |
| `calibrar.py` | Calibra o limiar de relevância. |
| `avaliar_recuperacao.py` | Avalia a qualidade da recuperação vetorial. |
| `core/controller.py` | Gerencia os chats, modos e fluxo do agente. |
| `core/mode_selection.py` | Identifica o modo pela primeira mensagem. |
| `core/policy.py` | Implementa a política de utilização das fontes. |
| `modes/` | Implementa os três modos de funcionamento. |
| `services/llm.py` | Realiza chamadas ao modelo Ollama. |
| `services/rag.py` | Gerencia indexação, busca e reescrita de perguntas. |
| `services/prompts.py` | Centraliza os prompts do sistema. |
| `services/dados.py` | Implementa as rolagens determinísticas. |
| `storage/` | Gerencia o banco de dados SQLite. |
| `ui/` | Contém os componentes da interface gráfica. |
| `tests/` | Contém os testes automatizados. |

---

## 🚀 Instalação e execução

### 1. Pré-requisitos

Antes de iniciar, certifique-se de possuir:

- **Python:** versões 3.10 a 3.13 (recomendado: 3.12).
- **Ollama:** instalado e configurado.
- **Memória RAM:** aproximadamente 4 GB a 8 GB livres.
- **Armazenamento:** aproximadamente 6 GB disponíveis.
- **Placa de vídeo:** opcional, mas pode acelerar a execução.

> Versões do Python 3.14 e 3.15 ainda podem apresentar incompatibilidade com algumas dependências.

#### Instalação do Python

- **Windows:** [Download do Python](https://www.python.org/downloads/). Marque a opção `Add python.exe to PATH`.
- **Fedora:**

```bash
sudo dnf install python3.12
```

- **Ubuntu / Debian:**

```bash
sudo apt install python3.12 python3.12-venv
```

- **openSUSE:**

```bash
sudo zypper install python312
```

- **macOS:**

```bash
brew install python@3.12
```

#### Instalação do Ollama

Acesse o site oficial:

[https://ollama.com](https://ollama.com)

No Linux, utilize:

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

Após a instalação, baixe o modelo padrão:

```bash
ollama pull qwen2.5:3b
```

---

### 2. Clonando o repositório

Clone o projeto do GitHub:

```bash
git clone https://github.com/FredsonArthur/tomo-ai.git
```

Entre na pasta:

```bash
cd tomo-ai
```

---

### 3. Instalação das dependências

#### Opção A — Instalação automática (recomendada)

O instalador cria o ambiente virtual, instala as bibliotecas necessárias e executa o diagnóstico ao final.

```bash
python instalar.py
```

No Windows, caso o comando `python` não funcione:

```powershell
py instalar.py
```

#### Opção B — Instalação manual

**Linux e macOS:**

```bash
python3.12 -m venv venv
source venv/bin/activate
```

**Windows (PowerShell ou Prompt de Comando):**

```powershell
py -3.12 -m venv venv
venv\Scripts\activate
```

Com o ambiente virtual ativado, instale as dependências:

```bash
pip install -r requirements.txt
```

**Opcional — Linux:**

Para evitar o download de bibliotecas de GPU desnecessárias do PyTorch, pode-se instalar previamente a versão CPU:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

---

### 4. Verificação do ambiente

Após a instalação, execute o diagnóstico:

```bash
python -m rpgassistant.diagnostico
```

O diagnóstico verifica as condições necessárias para executar o aplicativo.

---

### 5. Preparação das fontes

O Tomo AI inicia sem conhecimento prévio e permite anexar documentos diretamente em cada conversa.

Formatos aceitos:

- `.md`
- `.pdf`

Cada conversa mantém suas próprias fontes e seu próprio índice vetorial.

> Na primeira indexação, o modelo de embeddings será baixado automaticamente. Portanto, é necessária uma conexão com a internet nesse primeiro momento.

#### Acervo global opcional

Caso deseje manter um acervo compartilhado entre diferentes conversas, coloque os documentos nas seguintes pastas:

```text
data/
└── rulebooks/
    ├── core/
    └── suplements/
```

Em seguida, execute:

```bash
python -m rpgassistant.indexar
```

> Os livros oficiais de D&D são protegidos por direitos autorais. Utilize apenas cópias que você possui e evite publicá-las no repositório.

---

### 6. Calibração da relevância

Para testar perguntas dentro e fora do escopo dos documentos e obter uma sugestão de configuração do limiar de relevância:

```bash
python -m rpgassistant.calibrar
```

O script auxilia na definição do parâmetro `RPG_RELEVANCIA_MINIMA`.

---

### 7. Avaliação da recuperação

Para avaliar a qualidade da busca vetorial, execute:

```bash
python -m rpgassistant.avaliar_recuperacao
```

O programa mede:

- Acertos em primeiro lugar.
- Precisão no Top-3.
- Precisão no Top-k.
- MRR (*Mean Reciprocal Rank*).

---

### 8. Executando a aplicação

Com todas as etapas concluídas, inicie o aplicativo:

```bash
python main.py
```

Se o Ollama não estiver em execução, o aplicativo tentará iniciar o serviço automaticamente.

---

## 🎮 Como utilizar

Após abrir o aplicativo, crie uma conversa e escolha o modo desejado na primeira mensagem.

### 🧙 Modo Assistente

Anexe documentos à conversa e faça perguntas sobre o conteúdo.

Exemplos:

```text
Como funciona a condição Agarrado?
```

```text
Crie um NPC estalajadeiro.
```

Perguntas fora do escopo dos documentos, como "O que é uma rede neural?", serão recusadas.

### 🗺️ Modo Mestre

Em um novo chat, envie:

```text
2
```

Ou:

```text
Seja meu mestre.
```

Escolha o cenário e a ficha do personagem para iniciar a aventura.

Exemplos de ações:

```text
Olho ao redor.
```

```text
Ataco o esqueleto com a espada.
```

### ⚔️ Modo Jogador

Em um novo chat, envie:

```text
3
```

Defina seu personagem e escolha o perfil de interpretação.

O usuário assume o papel de Mestre, narrando as cenas e conduzindo a aventura.

Ao terminar, utilize:

```text
/feedback
```

---

## ⌨️ Atalhos de teclado

| Atalho | Ação |
|---|---|
| `Ctrl + N` | Criar novo chat. |
| `F2` | Renomear conversa. |
| `Botão direito` | Abrir opções para renomear ou excluir conversa. |
| `Enter` | Enviar mensagem. |
| `Shift + Enter` | Quebrar linha sem enviar. |

---

## ⚙️ Configurações

As configurações principais estão centralizadas em:

```text
rpgassistant/config.py
```

Também é possível alterar determinados parâmetros por meio de variáveis de ambiente.

### Variáveis disponíveis

| Variável | Descrição | Padrão |
|---|---|---|
| `OLLAMA_MODEL` | Modelo utilizado pelo Ollama. | `qwen2.5:3b` |
| `OLLAMA_NUM_CTX` | Tamanho da janela de contexto em tokens. | `8192` |
| `RPG_RELEVANCIA_MINIMA` | Limiar de relevância do Assistente (0 a 1). | `0.30` |
| `RPG_DATA_DIR` | Diretório de armazenamento de fontes, vetores e conversas. | `data/` do projeto |

> O valor `0` em `RPG_RELEVANCIA_MINIMA` desativa a barreira de relevância.

### Exemplos de configuração

**Linux / macOS:**

```bash
OLLAMA_MODEL=llama3 \
OLLAMA_NUM_CTX=4096 \
python main.py
```

**Windows (PowerShell):**

```powershell
$env:OLLAMA_MODEL = "llama3"
$env:OLLAMA_NUM_CTX = "4096"
python main.py
```

---

## 🧪 Testes automatizados

Para executar os testes do projeto:

```bash
python -m unittest discover -s tests -t .
```

Os testes simulam o Ollama, a base vetorial e o Qt, permitindo executar a suíte sem precisar de um servidor ativo ou documentos indexados.

---

## 🔧 Solução de problemas

| Problema | Possível solução |
|---|---|
| `Microsoft Visual C++ 14.0 or greater is required` (Windows) | Utilize Python 3.12, remova o ambiente virtual `venv` e execute novamente `instalar.py`. |
| `Could not open requirements file: requirements.txt` | Certifique-se de estar dentro da pasta do projeto (`cd tomo-ai`) antes de executar o comando. |
| `Não foi possível usar o Ollama` | Verifique se o serviço está ativo (`ollama serve`) e se o modelo foi baixado (`ollama list`). Caso necessário, execute `ollama pull qwen2.5:3b`. |
| `Nenhuma fonte indexada neste chat` | Anexe um documento `.md` ou `.pdf` à conversa antes de consultar o Assistente. |
| Respostas lentas em GPUs integradas AMD/Intel no Linux | Verifique a execução com `ollama ps`. Para tentar utilizar Vulkan, configure o serviço do Ollama conforme as instruções abaixo. |
| `Could not load the Qt platform plugin xcb` (Linux) | Instale `xcb-util-cursor` no Fedora ou `libxcb-cursor0` no Ubuntu/Debian. |
| O Assistente recusa perguntas que deveria responder | Execute `python -m rpgassistant.calibrar` e ajuste `RPG_RELEVANCIA_MINIMA`. |
| A IA ignora regras do prompt | Verifique a contagem de `Prompt Tokens` no rodapé da resposta. Caso esteja próxima de `OLLAMA_NUM_CTX`, reduza o histórico ou ajuste o contexto. |

### Aceleração Vulkan no Linux

Para tentar ativar a aceleração por GPU integrada no serviço Ollama, crie o arquivo:

```text
/etc/systemd/system/ollama.service.d/vulkan.conf
```

Adicione:

```ini
[Service]
Environment="OLLAMA_VULKAN=1"
```

Reinicie o serviço:

```bash
sudo systemctl daemon-reload
sudo systemctl restart ollama
```

Outra alternativa é reduzir a janela de contexto:

```bash
OLLAMA_NUM_CTX=4096
```

---

## ⚠️ Limitações conhecidas

- A qualidade da interpretação depende do modelo local selecionado. O padrão é `qwen2.5:3b`, mas modelos maiores, como `llama3`, podem ser utilizados por meio de `OLLAMA_MODEL`, desde que o hardware permita.
- O modo Assistente responde exclusivamente com base nos documentos indexados na conversa. Perguntas fora desse escopo são recusadas.
- As rolagens do Mestre são realizadas em Python, mas o cálculo final de dano e PV ainda é feito pelo modelo.
- A ficha do personagem é armazenada como texto livre e interpretada pelo modelo.
- Cada conversa possui um modo fixo. Para alternar entre Assistente, Mestre e Jogador, é necessário abrir um novo chat.

---

## 👨‍💻 Desenvolvedor

**Fredson Arthur da Silva Gomes**

Projeto de âmbito acadêmico e de investigação, com foco em:

- Engenharia de Software.
- Sistemas Operacionais.
- Inteligência Artificial.
- Modelos de Linguagem Locais (LLMs).
- Recuperação Aumentada por Geração (RAG).
- Desenvolvimento de agentes inteligentes.