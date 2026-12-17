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