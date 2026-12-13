# 🎲 Tomo AI — RPG AI Assistant (D&D 5e)

> Um aplicativo de desktop com IA que roda **localmente no seu computador**, sem necessidade de internet após a instalação, para apoiar Mestres e Jogadores de *Dungeons & Dragons 5e* (edições 2024/2025). Ele responde dúvidas com base nas fontes fornecidas e, quando solicitado, pode atuar como Mestre de uma aventura ou como jogador.

Projeto da disciplina **Tópicos Especiais em Inteligência Artificial**: um agente baseado em LLM local aplicado a um problema real, utilizando tokenização, embeddings, Transformers, engenharia de prompt e RAG com fontes dinâmicas e isoladas por conversa.

---

## ✨ O que ele faz

O aplicativo possui vários chats, todos salvos localmente. Ao fechar e abrir novamente, as conversas são restauradas. Cada chat começa sem conhecimento prévio embutido, utiliza fontes fornecidas pelo usuário e mantém essas fontes isoladas por conversa. Cada chat possui um modo fixo, escolhido na primeira mensagem.

| Modo | O que a IA faz | Como selecionar |
|---|---|---|
| 🧙 **Assistente** | Responde dúvidas sobre regras e lore, além de criar NPCs, encontros e itens com base nas fontes indexadas naquele chat. | `1`, `assistente` ou uma pergunta sobre regras |
| 🗺️ **Mestre** | Conduz uma aventura solo, descreve cenas, solicita testes, controla monstros e combates. | `2`, `mestre`, `/mestre` ou "seja meu mestre" |
| ⚔️ **Jogador** | Interpreta um personagem com perfil Iniciante, Tático, Roleplay ou Personalizado. | `3`, `jogador`, `/jogador` ou "quero ser o mestre" |

Para utilizar outro modo, abra um novo chat. Dentro de uma conversa existem os comandos `/ajuda` e `/feedback`.

### Destaques

- **Fontes isoladas por chat:** cada conversa mantém sua própria base vetorial. Perguntas fora do conteúdo disponível são recusadas.
- **Respostas com fontes:** o modo Assistente apresenta os documentos utilizados e a contagem de tokens.
- **Memória de conversa:** perguntas relacionadas ao contexto anterior são reescritas antes da busca nas fontes.
- **Combate:** os dados dos monstros são sorteados em Python, e o estado do combate é armazenado e enviado ao Mestre a cada turno.
- **Jogador sem metagame:** o modo Jogador não consulta os documentos; ele utiliza apenas as informações narradas pelo Mestre.
- **Interface responsiva:** o modelo roda em segundo plano, as respostas aparecem gradualmente e existe um botão para interromper a geração.
- **Tratamento de erros:** se o Ollama falhar, a pergunta retorna à caixa de texto e não é adicionada ao histórico.

---

## 🧠 Conceitos de IA aplicados

| Conceito | Onde aparece no projeto |
|---|---|
| **Tokenização** | O modelo trabalha com tokens e possui uma janela de contexto limitada, configurada por `OLLAMA_NUM_CTX`. |
| **Embeddings** | Os documentos são transformados em vetores com `paraphrase-multilingual-MiniLM-L12-v2`, armazenados no ChromaDB. |
| **Transformer** | O modelo Llama 3.2:3B, executado pelo Ollama, e o modelo de embeddings utilizam arquitetura baseada em Transformers. |
| **Engenharia de prompt** | Os prompts ficam em `rpgassistant/services/prompts.py`, definindo papéis, regras de conduta, contexto e formatos de resposta. |
| **RAG** | As fontes são divididas em trechos, transformadas em embeddings, recuperadas por similaridade e utilizadas como contexto para a resposta. |

---

## ⚙️ Como funciona

A aplicação utiliza uma interface PySide6 conectada ao controlador central, que gerencia os chats, os modos e as mensagens.

```text
Interface (PySide6)
       |
       v
core/controller.py
       |
       +---- core/mode_selection.py
       |
       +---- core/policy.py
       |
       +---- core/chats.py
       |          |
       |          v
       |       SQLite
       |
       +---- modes/
       |       |
       |       +---- assistente.py
       |       +---- mestre.py
       |       +---- jogador.py
       |
       +---- services/
               |
               +---- rag.py
               |       |
               |       v
               |    ChromaDB
               |
               +---- llm.py
                       |
                       v
                Ollama
                Llama 3.2:3B
```

---

## 🛠️ Stack

- **Linguagem:** Python 3.10+
- **Interface:** PySide6 (Qt)
- **LLM local:** Ollama com o modelo `llama3.2:3b`
- **RAG:** LangChain e ChromaDB
- **Embeddings:** `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
- **Conversas:** SQLite

---

## 📁 Estrutura do projeto

```text
tomo-ai/
├── main.py
├── instalar.py
├── requirements.txt
├── requirements-lock.txt
├── pyproject.toml
├── assets/
├── data/
│   ├── rulebooks/
│   │   ├── core/
│   │   └── suplements/
│   ├── vectordb/
│   └── chats.db
├── rpgassistant/
│   ├── config.py
│   ├── errors.py
│   ├── logs.py
│   ├── ambiente.py
│   ├── diagnostico.py
│   ├── indexar.py
│   ├── calibrar.py
│   ├── avaliar_recuperacao.py
│   ├── core/
│   │   ├── controller.py
│   │   ├── chats.py
│   │   ├── models.py
│   │   ├── mode_selection.py
│   │   ├── policy.py
│   │   ├── modos.py
│   │   └── historico.py
│   ├── modes/
│   │   ├── assistente.py
│   │   ├── mestre.py
│   │   └── jogador.py
│   ├── services/
│   │   ├── llm.py
│   │   ├── rag.py
│   │   ├── prompts.py
│   │   ├── dados.py
│   │   └── ollama_service.py
│   ├── storage/
│   │   ├── database.py
│   │   └── repository.py
│   └── ui/
└── tests/
```

---

## 🚀 Como executar

### 1. Pré-requisitos

- **Python 3.10 a 3.13**, preferencialmente Python 3.12.
- **Ollama:** https://ollama.com
- Aproximadamente 8 GB de RAM livres e espaço em disco para o modelo, embeddings e dependências.
- Conexão com a internet durante a instalação e o primeiro download dos modelos.

Confira sua versão do Python:

```bash
python --version
```

Instale o Ollama pelo site oficial ou, no Linux, execute:

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

Baixe o modelo utilizado pelo projeto:

```bash
ollama pull llama3.2:3b
```

Confira se o modelo foi instalado:

```bash
ollama list
```

### 2. Baixar o projeto e instalar as dependências

Clone o repositório:

```bash
git clone https://github.com/FredsonArthur/tomo-ai.git
cd tomo-ai
```

**Instalação automática (recomendada):**

```bash
python instalar.py
```

No Windows, caso necessário:

```bash
py instalar.py
```

O instalador procura uma versão compatível do Python, cria o ambiente virtual, instala as bibliotecas e executa o diagnóstico.

**Instalação manual:**

Linux e macOS:

```bash
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Windows:

```powershell
py -3.12 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

No Linux, opcionalmente, é possível instalar o PyTorch para CPU antes das demais dependências:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

Para conferir a instalação:

```bash
python -m rpgassistant.diagnostico
```

### 3. Adicionar fontes de conhecimento

O Tomo AI permite anexar arquivos `.md` ou `.pdf` diretamente em cada conversa pela interface gráfica. Cada chat mantém suas próprias fontes.

Na primeira indexação, o modelo de embeddings será baixado. Essa etapa precisa de internet.

Opcionalmente, é possível manter um acervo global compartilhado entre chats. Coloque os arquivos em:

```text
data/rulebooks/core/
data/rulebooks/suplements/
```

Depois execute:

```bash
python -m rpgassistant.indexar
```

Utilize apenas materiais que você possui e evite publicar livros protegidos por direitos autorais no repositório.

### 4. Calibrar o limiar do Assistente

O Assistente recusa perguntas cujo melhor trecho encontrado tenha similaridade abaixo do valor configurado em `relevancia_minima`.

Para calibrar:

```bash
python -m rpgassistant.calibrar
```

O script apresenta perguntas dentro e fora do tema, calcula a similaridade e sugere um limiar.

Para aplicar um valor sugerido, por exemplo `0.35`:

Linux e macOS:

```bash
RPG_RELEVANCIA_MINIMA=0.35 python main.py
```

Windows PowerShell:

```powershell
$env:RPG_RELEVANCIA_MINIMA = "0.35"; python main.py
```

Windows Prompt de Comando:

```cmd
set "RPG_RELEVANCIA_MINIMA=0.35" && python main.py
```

Também é possível alterar o valor padrão em `rpgassistant/config.py`.

### 5. Medir a qualidade da busca

Para avaliar se a busca encontra os trechos corretos:

```bash
python -m rpgassistant.avaliar_recuperacao
```

O script apresenta métricas de recuperação e mostra a posição em que o primeiro resultado correto aparece.

Também é possível fornecer perguntas próprias:

```bash
python -m rpgassistant.avaliar_recuperacao --perguntas minhas_perguntas.txt --k 5
```

Formato de cada linha:

```text
Quanto tempo dura um descanso longo? | at least 8 hours ; pelo menos 8 horas | Player's Handbook
```

Se necessário, ajuste `chunk_size` e `chunk_overlap` em `rpgassistant/config.py`. Após alterar esses parâmetros, reindexe os documentos e execute a avaliação novamente.

### 6. Abrir o aplicativo

```bash
python main.py
```

O aplicativo utiliza o modelo `llama3.2:3b` por padrão. Caso o Ollama não esteja rodando, o programa tenta iniciar o serviço automaticamente.

Se necessário, inicie manualmente:

```bash
ollama serve
```

---

## 💬 Exemplos de uso

**Assistente**

Anexe uma fonte no chat e pergunte:

- "Como funciona a condição Agarrado?"
- "Crie um NPC estalajadeiro."

Uma pergunta fora do conteúdo dos documentos será recusada.

**Mestre**

Em um chat novo, digite `2` ou "seja meu mestre". Escolha o cenário e a ficha e comece a aventura.

Exemplos:

- "Olho ao redor."
- "Ataco o esqueleto com a espada."
- "Tirei 16 no dado."

**Jogador**

Em um chat novo, digite `3`, defina seu personagem e o perfil. Depois, narre a cena como Mestre.

Ao terminar, utilize `/feedback` ou o botão de feedback.

**Atalhos**

- `Ctrl + N`: novo chat.
- `F2`: renomear chat.
- Botão direito na lista: renomear ou excluir.
- `Enter`: enviar mensagem.
- `Shift + Enter`: quebrar linha.

---

## 🔧 Configuração

Os parâmetros ficam em `rpgassistant/config.py`.

| Variável | O que muda | Padrão |
|---|---|---|
| `OLLAMA_MODEL` | Modelo do Ollama | `llama3.2:3b` |
| `OLLAMA_NUM_CTX` | Janela de contexto em tokens | `8192` |
| `RPG_RELEVANCIA_MINIMA` | Limiar de relevância do Assistente | `0.30` |
| `RPG_DATA_DIR` | Pasta de dados | `data/` |

O modelo precisa estar baixado no Ollama antes de ser utilizado.

**Exemplo no Linux e macOS:**

```bash
OLLAMA_MODEL=llama3.2:3b python main.py
```

**Windows PowerShell:**

```powershell
$env:OLLAMA_MODEL = "llama3.2:3b"; python main.py
```

**Windows Prompt de Comando:**

```cmd
set "OLLAMA_MODEL=llama3.2:3b" && python main.py
```

No Linux e macOS, a variável vale apenas para aquela execução. No Windows, ela permanece definida até o fechamento do terminal.

Alterar `embedding_model`, `chunk_size` ou `chunk_overlap` em `config.py` exige reindexar os documentos.

---

## 🧪 Testes

Execute os testes automatizados:

```bash
python -m unittest discover -s tests -t .
```

Os testes simulam o Ollama, a base vetorial e o Qt. Assim, podem rodar sem o Ollama, sem documentos indexados e sem abrir a janela do aplicativo.

Se o PySide6 estiver instalado, `tests/test_ui_qt.py` também pode executar a interface em modo offscreen.

---

## 🩺 Solução de problemas

| Problema | Solução |
|---|---|
| Erro de instalação do Microsoft Visual C++ ou pacote que falha ao compilar | Instale o Python 3.12, apague a pasta `venv` e refaça a instalação. |
| Bibliotecas aparecem como "NÃO INSTALADO" no diagnóstico | Verifique se o ambiente virtual foi criado com uma versão compatível do Python. |
| `Could not open requirements file` | Entre na pasta do projeto antes de executar o comando. |
| Download do PyTorch apresenta timeout | O passo de instalação separado do PyTorch para CPU é opcional. |
| Aplicativo fecha ao abrir | Execute `python main.py` pelo terminal e confira a mensagem de erro ou rode o diagnóstico. |
| Não foi possível usar o Ollama | Verifique se o serviço está ativo com `ollama serve`. |
| Modelo não encontrado | Execute `ollama list` e, se necessário, `ollama pull llama3.2:3b`. |
| Nenhuma fonte indexada neste chat | Anexe um arquivo `.md` ou `.pdf` antes de consultar o Assistente. |
| Assistente recusa perguntas que deveria responder | Calibre o limiar com `python -m rpgassistant.calibrar`. |
| Assistente responde perguntas fora do tema | Aumente o limiar de relevância e calibre novamente. |
| Erro do plugin Qt `xcb` no Linux | No Fedora, instale `xcb-util-cursor`; no Ubuntu/Debian, instale `libxcb-cursor0`. |
| Respostas muito lentas | Confira o uso do modelo com `ollama ps` e considere reduzir `OLLAMA_NUM_CTX` ou utilizar um modelo menor. |
| IA ignora regras do prompt | Confira a quantidade de tokens utilizada e se o prompt está ultrapassando a janela de contexto. |
| Banco de chats não abre | Renomeie `data/chats.db` para guardar uma cópia e abra o aplicativo novamente. |

---

## ⚠️ Limitações conhecidas

- A qualidade das respostas depende do modelo Llama 3.2:3B. Como se trata de um modelo compacto, ele pode cometer erros em regras, cálculos ou interpretações. Confira as respostas importantes nas fontes.
- O Assistente responde somente ao conteúdo coberto pelos documentos indexados no chat.
- O limiar de relevância pode precisar de calibração conforme o conteúdo e o estilo dos documentos.
- A citação indica o arquivo e, nos PDFs, a página; ainda não indica necessariamente a seção exata.
- O dado do Mestre é sorteado em Python, mas os cálculos de dano e pontos de vida ainda dependem do modelo.
- O estado do combate também depende de o modelo produzir corretamente a linha `[ESTADO]`.
- A ficha do personagem é um texto livre interpretado pelo modelo.
- Cada chat possui um modo fixo. Para trocar de modo, abra outra conversa.

---

## 👥 Autoria

**Desenvolvido por Fredson Arthur da Silva Gomes**

Projeto de âmbito acadêmico e de investigação focado em Engenharia de Software, Sistemas Operacionais e Aplicações Práticas de Inteligência Artificial Local.