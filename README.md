# docling-rag-api

API em **Python + FastAPI** (organizada no padrão **MVC**) para extrair texto e estrutura de arquivos PDF e convertê-los em **Markdown estruturado** utilizando a biblioteca [Docling](https://github.com/DS4SD/docling).

Projeto desenvolvido como etapa inicial de uma pipeline de ingestão para agentes **RAG (*Retrieval-Augmented Generation*)**, mantendo a extração original auditável antes das etapas de sanitização, *chunking* e *embeddings*.

## Stack Tecnológica

- **Python 3.12+**
- **FastAPI** e **Uvicorn**
- **Pydantic / Pydantic-Settings**
- **Docling** (análise de layout e conversão de PDF para Markdown)

## Estrutura do Projeto

```text
docling-rag-api/
├── src/
│   └── docling_rag_api/
│       ├── config/
│       │   └── settings.py             # Configurações via variáveis de ambiente
│       ├── models/
│       │   └── document.py             # Schemas Pydantic de resposta e erro
│       ├── services/
│       │   └── pdf_converter.py        # Serviço de conversão usando Docling
│       ├── controllers/
│       │   └── conversion_controller.py # Validação de upload e arquivo temporário
│       ├── views/
│       │   └── conversion_routes.py    # Rotas HTTP FastAPI
│       └── main.py                     # Ponto de entrada da aplicação
├── requirements.txt
└── .gitignore


## Como Executar Localmente

### 1. Clonar o repositório e criar o ambiente virtual

```bash
git clone https://github.com/SEU_USUARIO/docling-rag-api.git
cd docling-rag-api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Baixar os modelos do Docling (opcional, recomendado)

Para evitar downloads durante a primeira requisição HTTP, baixe os modelos no cache local antecipadamente:

```bash
HF_HUB_DISABLE_XET=1 docling-tools models download
```

*(A variável `HF_HUB_DISABLE_XET=1` desativa o transporte Xet do Hugging Face Hub e força o download HTTP padrão caso haja instabilidade de rede.)*

### 3. Iniciar o servidor

```bash
HF_HUB_DISABLE_XET=1 PYTHONPATH=src uvicorn docling_rag_api.main:app
```

*(Durante testes de conversão, rodar sem `--reload` evita reinicializações automáticas do `WatchFiles`.)*

Acesse a documentação interativa (Swagger UI) em: `http://127.0.0.1:8000/docs`

## Endpoints Principais

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/health` | Verifica se a API está em execução |
| `POST` | `/api/v1/documents/convert-to-markdown` | Recebe um `.pdf` (`multipart/form-data`, campo `file`) e retorna o Markdown + metadados 
