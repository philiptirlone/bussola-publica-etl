# ==============================================================================
# 1. OS IMPORTS (As ferramentas de limpeza e conexão com o banco)
# ==============================================================================
import os        # Para lidar com caminhos de pastas no Windows (ex: data\raw\...)
import json      # Para abrir e ler os arquivos .json que salvamos na Etapa 2
import logging   # Para mostrar mensagens organizadas de progresso no terminal
import pandas as pd  # O "Excel superpoderoso" do Python para limpar e organizar tabelas
from dotenv import load_dotenv      # Lê as senhas que guardamos no arquivo .env
from sqlalchemy import create_engine  # Cria a "ponte" de conexão entre o Python e o Supabase

# ==============================================================================
# 2. CONFIGURAÇÕES INICIAIS
# ==============================================================================
# Carrega as variáveis do arquivo .env para a memória do Python
load_dotenv()

# Configura o formato das mensagens no terminal
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)

RAW_DIR = os.path.join("data", "raw")
DATABASE_URL = os.getenv("DATABASE_URL")  # Pega o endereço do Supabase de dentro do .env


# ==============================================================================
# 3. FUNÇÃO AUXILIAR PARA LER OS ARQUIVOS BRUTOS
# ==============================================================================
def carregar_json_bruto(nome_arquivo: str) -> pd.DataFrame:
    """Lê um arquivo JSON da pasta data/raw e transforma em uma tabela (DataFrame) do Pandas."""
    caminho = os.path.join(RAW_DIR, nome_arquivo)

    with open(caminho, "r", encoding="utf-8") as f:
        dados = json.load(f)

    # json_normalize "achata" o JSON e transforma cada item em uma linha de tabela
    df = pd.json_normalize(dados)
    logging.info(f"Arquivo '{nome_arquivo}' carregado: {len(df)} linhas encontradas.")
    return df


# ==============================================================================
# 4. FUNÇÕES DE LIMPEZA E QUALIDADE DE DADOS (Data Quality)
# ==============================================================================
def tratar_deputados(df: pd.DataFrame) -> pd.DataFrame:
    """Limpa e padroniza a tabela dimensão de deputados."""
    # Seleciona apenas as colunas importantes para o negócio
    colunas = ["id", "nome", "siglaPartido", "siglaUf", "idLegislatura", "urlFoto", "email"]
    colunas_existentes = [c for c in colunas if c in df.columns]
    df = df[colunas_existentes].copy()

    # Renomeia para padrão snake_case (letras minúsculas com underline, padrão em bancos SQL)
    df = df.rename(columns={
        "siglaPartido": "sigla_partido",
        "siglaUf": "sigla_uf",
        "idLegislatura": "id_legislatura",
        "urlFoto": "url_foto"
    })

    # Qualidade: remove registros sem ID ou duplicados
    df = df.dropna(subset=["id", "nome"])
    df = df.drop_duplicates(subset=["id"])
    return df


def tratar_partidos(df: pd.DataFrame) -> pd.DataFrame:
    """Limpa e padroniza a tabela dimensão de partidos."""
    colunas = ["id", "sigla", "nome"]
    colunas_existentes = [c for c in colunas if c in df.columns]
    df = df[colunas_existentes].copy()

    df = df.dropna(subset=["id", "sigla"])
    df = df.drop_duplicates(subset=["id"])
    return df


def tratar_proposicoes(df: pd.DataFrame) -> pd.DataFrame:
    """Limpa e padroniza a tabela fato de proposições (projetos de lei, PECs, etc.)."""
    colunas = ["id", "siglaTipo", "codTipo", "numero", "ano", "ementa", "dataApresentacao"]
    colunas_existentes = [c for c in colunas if c in df.columns]
    df = df[colunas_existentes].copy()

    df = df.rename(columns={
        "siglaTipo": "sigla_tipo",
        "codTipo": "cod_tipo",
        "dataApresentacao": "data_apresentacao"
    })

    # Qualidade: proposição precisa ter ID e texto (ementa) para a IA analisar depois
    df = df.dropna(subset=["id", "ementa"])
    df = df.drop_duplicates(subset=["id"])

    # Converte texto de data para formato real de data/hora
    if "data_apresentacao" in df.columns:
        df["data_apresentacao"] = pd.to_datetime(df["data_apresentacao"], errors="coerce")

    return df


def tratar_votacoes(df: pd.DataFrame) -> pd.DataFrame:
    """Limpa e padroniza a tabela fato de votações."""
    colunas = ["id", "data", "dataHoraRegistro", "siglaOrgao", "descricao", "aprovacao"]
    colunas_existentes = [c for c in colunas if c in df.columns]
    df = df[colunas_existentes].copy()

    df = df.rename(columns={
        "dataHoraRegistro": "data_hora_registro",
        "siglaOrgao": "sigla_orgao"
    })

    df = df.dropna(subset=["id"])
    df = df.drop_duplicates(subset=["id"])

    if "data" in df.columns:
        df["data"] = pd.to_datetime(df["data"], errors="coerce").dt.date

    return df


# ==============================================================================
# 5. FUNÇÃO PRINCIPAL (Orquestra a leitura, limpeza e envio ao Supabase)
# ==============================================================================
def main():
    # Verifica se o endereço do banco foi lido corretamente do .env
    if not DATABASE_URL:
        logging.error("DATABASE_URL não encontrada! Verifique o seu arquivo .env.")
        return

    logging.info("Conectando ao PostgreSQL (Supabase)...")
    engine = create_engine(DATABASE_URL)

    # 1. Carrega os 4 arquivos brutos
    df_dep_raw = carregar_json_bruto("deputados_raw.json")
    df_par_raw = carregar_json_bruto("partidos_raw.json")
    df_prop_raw = carregar_json_bruto("proposicoes_raw.json")
    df_vot_raw = carregar_json_bruto("votacoes_raw.json")

    # 2. Aplica as regras de limpeza (Transformação)
    logging.info("Aplicando regras de limpeza e modelagem...")
    dim_deputados = tratar_deputados(df_dep_raw)
    dim_partidos = tratar_partidos(df_par_raw)
    fato_proposicoes = tratar_proposicoes(df_prop_raw)
    fato_votacoes = tratar_votacoes(df_vot_raw)

    # 3. Envia as 4 tabelas organizadas para o Supabase (Carga / Load)
    # if_exists="replace" recria a tabela limpa a cada execução de teste
    logging.info("Enviando tabelas para o Supabase...")
    dim_deputados.to_sql("dim_deputados", engine, if_exists="replace", index=False)
    logging.info(f"Tabela 'dim_deputados' carregada ({len(dim_deputados)} registros).")

    dim_partidos.to_sql("dim_partidos", engine, if_exists="replace", index=False)
    logging.info(f"Tabela 'dim_partidos' carregada ({len(dim_partidos)} registros).")

    fato_proposicoes.to_sql("fato_proposicoes", engine, if_exists="replace", index=False)
    logging.info(f"Tabela 'fato_proposicoes' carregada ({len(fato_proposicoes)} registros).")

    fato_votacoes.to_sql("fato_votacoes", engine, if_exists="replace", index=False)
    logging.info(f"Tabela 'fato_votacoes' carregada ({len(fato_votacoes)} registros).")

    logging.info("Carga no Supabase concluída com sucesso!")


if __name__ == "__main__":
    main()