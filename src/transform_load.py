import os
import json
import logging
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text, inspect

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)

RAW_DIR = os.path.join("data", "raw")
DATABASE_URL = os.getenv("DATABASE_URL")


def carregar_json_bruto(nome_arquivo: str) -> pd.DataFrame:
    """Lê um arquivo JSON da pasta data/raw e transforma em DataFrame."""
    caminho = os.path.join(RAW_DIR, nome_arquivo)
    with open(caminho, "r", encoding="utf-8") as f:
        dados = json.load(f)

    df = pd.json_normalize(dados)
    logging.info(f"Arquivo '{nome_arquivo}' carregado: {len(df)} linhas encontradas.")
    return df


def tratar_deputados(df: pd.DataFrame) -> pd.DataFrame:
    colunas = ["id", "nome", "siglaPartido", "siglaUf", "idLegislatura", "urlFoto", "email"]
    colunas_existentes = [c for c in colunas if c in df.columns]
    df = df[colunas_existentes].copy()

    df = df.rename(columns={
        "siglaPartido": "sigla_partido",
        "siglaUf": "sigla_uf",
        "idLegislatura": "id_legislatura",
        "urlFoto": "url_foto"
    })

    df = df.dropna(subset=["id", "nome"])
    df = df.drop_duplicates(subset=["id"])
    return df


def tratar_partidos(df: pd.DataFrame) -> pd.DataFrame:
    colunas = ["id", "sigla", "nome"]
    colunas_existentes = [c for c in colunas if c in df.columns]
    df = df[colunas_existentes].copy()

    df = df.dropna(subset=["id", "sigla"])
    df = df.drop_duplicates(subset=["id"])
    return df


def tratar_proposicoes(df: pd.DataFrame) -> pd.DataFrame:
    colunas = ["id", "siglaTipo", "codTipo", "numero", "ano", "ementa", "dataApresentacao"]
    colunas_existentes = [c for c in colunas if c in df.columns]
    df = df[colunas_existentes].copy()

    df = df.rename(columns={
        "siglaTipo": "sigla_tipo",
        "codTipo": "cod_tipo",
        "dataApresentacao": "data_apresentacao"
    })

    df = df.dropna(subset=["id", "ementa"])
    df = df.drop_duplicates(subset=["id"])

    if "data_apresentacao" in df.columns:
        df["data_apresentacao"] = pd.to_datetime(df["data_apresentacao"], errors="coerce")

    return df


def tratar_votacoes(df: pd.DataFrame) -> pd.DataFrame:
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


def carregar_incremental(df: pd.DataFrame, nome_tabela: str, engine) -> None:
    """Insere apenas os registros cujo 'id' ainda não existe na tabela do banco."""
    inspetor = inspect(engine)

    if inspetor.has_table(nome_tabela):
        with engine.connect() as conn:
            resultado = conn.execute(text(f"SELECT id FROM {nome_tabela}"))
            ids_existentes = {row[0] for row in resultado}

        df_novos = df[~df["id"].isin(ids_existentes)].copy()
        ignorados = len(df) - len(df_novos)

        if len(df_novos) > 0:
            df_novos.to_sql(nome_tabela, engine, if_exists="append", index=False)
            logging.info(
                f"Tabela '{nome_tabela}': {len(df_novos)} novos registros inseridos "
                f"({ignorados} já existentes preservados)."
            )
        else:
            logging.info(
                f"Tabela '{nome_tabela}': nenhum registro novo ({ignorados} já existentes preservados)."
            )
    else:
        df.to_sql(nome_tabela, engine, if_exists="replace", index=False)
        logging.info(f"Tabela '{nome_tabela}' criada com {len(df)} registros.")


def main():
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

    # 2. Aplica as regras de limpeza
    logging.info("Aplicando regras de limpeza e modelagem...")
    dim_deputados = tratar_deputados(df_dep_raw)
    dim_partidos = tratar_partidos(df_par_raw)
    fato_proposicoes = tratar_proposicoes(df_prop_raw)
    fato_votacoes = tratar_votacoes(df_vot_raw)

    # 3. Carga incremental no Supabase (preserva histórico e colunas da IA)
    logging.info("Iniciando carga incremental no Supabase...")
    carregar_incremental(dim_deputados, "dim_deputados", engine)
    carregar_incremental(dim_partidos, "dim_partidos", engine)
    carregar_incremental(fato_proposicoes, "fato_proposicoes", engine)
    carregar_incremental(fato_votacoes, "fato_votacoes", engine)

    logging.info("Carga incremental no Supabase concluída com sucesso!")


if __name__ == "__main__":
    main()