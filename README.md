# 🧭 Bússola Pública — Pipeline de Inteligência Legislativa (ETL + IA + n8n)

Pipeline completo de Engenharia de Dados e Inteligência Artificial desenvolvido para coletar, modelar, enriquecer e monitorar automaticamente a atividade legislativa da Câmara dos Deputados do Brasil.

## 🏗️ Arquitetura da Solução

1. **Extração (`src/extract.py`):** Coleta paginada e resiliente via API REST de Dados Abertos da Câmara (`/deputados`, `/partidos`, `/proposicoes` e `/votacoes`) cobrindo uma janela de 30 dias, com persistência na camada Bronze (`data/raw/`).
2. **Transformação e Carga (`src/transform_load.py`):** Limpeza, deduplicação, tipagem de datas e modelagem dimensional (Star Schema) com carga incremental no **PostgreSQL (Supabase)** (`dim_deputados`, `dim_partidos`, `fato_proposicoes` e `fato_votacoes`).
3. **Camada de IA (`src/enrich_ai.py`):** Classificação temática automática (`tema_ia`) e geração de resumos executivos em linguagem de negócios (`resumo_executivo`) utilizando a API do **Google Gemini**.
4. **Orquestração e Alertas (`n8n/workflow_bussola_publica.json`):** Workflow agendado diariamente às 06:00 no **n8n Cloud** que consulta as proposições classificadas no Supabase e consolida o boletim executivo diário.

![Workflow n8n](docs/n8n_workflow.png)

## 📂 Estrutura do Repositório

```text
bussola-publica-etl/
├── data/raw/                        # Camada Bronze (JSONs brutos - ignorada no Git)
├── docs/                            # Evidências visuais e diagramas
│   └── n8n_workflow.png             # Print da execução do fluxo no n8n
├── n8n/                             # Automação e orquestração
│   └── workflow_bussola_publica.json
├── src/                             # Scripts Python do pipeline
│   ├── extract.py                   # Extração da API da Câmara (30 dias)
│   ├── transform_load.py            # Limpeza, Star Schema e carga incremental
│   └── enrich_ai.py                 # Classificação e resumo com Gemini
├── .env.example                     # Modelo de variáveis de ambiente
├── .gitignore                       # Proteção de credenciais e arquivos temporários
└── requirements.txt                 # Dependências Python do projeto

🚀 Como Executar Localmente
Clone o repositório e crie o ambiente virtual:

git clone [https://github.com/philiptirlone/bussola-publica-etl.git](https://github.com/philiptirlone/bussola-publica-etl.git)
cd bussola-publica-etl
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

Configure as variáveis de ambiente:
Copie .env.example para .env e preencha DATABASE_URL (PostgreSQL/Supabase) e GEMINI_API_KEY.

Execute as etapas do pipeline:

Bash
python src/extract.py
python src/transform_load.py
python src/enrich_ai.py
Importe a automação no n8n:
Importe o arquivo n8n/workflow_bussola_publica.json na sua instância n8n e associe a credencial do PostgreSQL.