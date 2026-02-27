import geopandas as gpd
import pandas as pd
import zipfile
import io
import os
import shutil
import random
import warnings
from urllib.request import urlopen, Request
import time
import numpy as np
import json
import tempfile # Importar tempfile

warnings.filterwarnings("ignore")

# ----------------------------------------------------------------------
# 1️⃣  CONFIGURAÇÕES INICIAIS
# ----------------------------------------------------------------------
ESTADOS_FILTRO = ["MG", "ES", "GO", "DF"]
CODIGOS_UF = {31: "MG", 32: "ES", 52: "GO", 53: "DF"}
UF_IDS_FILTRO = list(CODIGOS_UF.keys())

OUTPUT_DIR = "dashboard_data"
os.makedirs(OUTPUT_DIR, exist_ok=True)

ARQUIVO_CSV_MESO = "Mesorregiões para ChatGPT.csv"
CAMINHO_ICMS_CSV = os.path.join("ICMS", "BRASIL_DADOS_COMPLETOS.csv")

URL_MUNICIPIOS = (
    "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/"
    "malhas_municipais/municipio_2024/Brasil/BR_Municipios_2024.zip"
)
# ✅ CORREÇÃO: URL atualizada para os dados de população do Censo 2022
URL_POPULACAO = (
    "https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Populacao_e_domicilios_"
    "Primeiros_resultados/Resultados_da_2a_apuracao_20231027/"
    "CD2022_Populacao_Coletada_Imputada_e_Total_Municipio_e_UF_20231222.xlsx"
)
URL_PIB = (
    "https://ftp.ibge.gov.br/Pib_Municipios/2021/base/base_de_dados_2010_2021_xlsx.zip"
)

PALETA_CORES = [
    "#e6194b", "#3cb44b", "#ffe119", "#4363d8", "#f58231",
    "#911eb4", "#46f0f0", "#f032e6", "#bcf60c", "#fabebe",
    "#008080", "#e6beff", "#9a6324", "#fffac8", "#800000",
    "#aaffc3", "#808000", "#ffd8b1", "#000075", "#808080",
    "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728"
]

# ----------------------------------------------------------------------
# 2️⃣  FUNÇÕES AUXILIARES
# ----------------------------------------------------------------------
def download_file_robust(url, is_zip=False, nome_tipo="Arquivo"):
    """Download com até 3 tentativas."""
    max_retries = 3
    for attempt in range(max_retries):
        print(f"\n⬇️  Baixando {nome_tipo} ({attempt + 1}/{max_retries})...")
        try:
            req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            response = urlopen(req, timeout=300)
            data = response.read()
            return io.BytesIO(data) if is_zip else data
        except Exception as e:
            print(f"   → Erro: {e}")
            time.sleep(2)
    return None


def fetch_populacao_real():
    """Extrai a população dos municípios (IBGE 2022)."""
    print("🌍 Processando População...")
    data = download_file_robust(URL_POPULACAO, nome_tipo="População")
    if not data:
        print("   ❌ Falha no download da população.")
        return pd.DataFrame()

    try:
        df_raw = pd.read_excel(io.BytesIO(data), header=None, engine="openpyxl")
        header_idx = None
        # Procurar pelo cabeçalho que contém "POP. TOTAL"
        for i, row in df_raw.iterrows():
            if row.astype(str).str.contains("POP. TOTAL").any():
                header_idx = i
                break
        if header_idx is None:
            print("   ❌ Cabeçalho 'POP. TOTAL' não encontrado no arquivo de população.")
            return pd.DataFrame()

        df = pd.read_excel(io.BytesIO(data), header=header_idx, engine="openpyxl")

        # colunas de interesse - usar 'in' para maior robustez
        col_uf = next((c for c in df.columns if "COD" in str(c).upper() and "UF" in str(c).upper()), None)
        col_mun = next((c for c in df.columns if "COD" in str(c).upper() and "MUNIC" in str(c).upper()), None)
        col_pop = next((c for c in df.columns if "POP. TOTAL" in str(c).upper()), None)

        if not (col_uf and col_mun and col_pop):
            print(f"   ❌ Colunas necessárias não encontradas: UF={col_uf}, MUN={col_mun}, POP={col_pop}")
            return pd.DataFrame()

        df = df.dropna(subset=[col_uf, col_mun, col_pop])
        df["populacao_raw"] = pd.to_numeric(df[col_pop], errors="coerce")
        df = df.dropna(subset=["populacao_raw"])

        df["CD_MUN_7"] = df[col_uf].astype(int).astype(str).str.zfill(2) + \
                         df[col_mun].astype(int).astype(str).str.zfill(5)

        result = df[df[col_uf].astype(int).isin(UF_IDS_FILTRO)][["CD_MUN_7", "populacao_raw"]]
        print(f"   ✅ {len(result)} registros de população processados.")
        return result
    except Exception as e:
        print(f"   ❌ Erro ao processar População: {e}")
        return pd.DataFrame()


def fetch_pib_real():
    """Extrai o PIB dos municípios (IBGE 2021)."""
    print("🌍 Processando PIB...")
    zip_stream = download_file_robust(URL_PIB, is_zip=True, nome_tipo="PIB")
    if not zip_stream:
        print("   ❌ Falha no download do PIB.")
        return pd.DataFrame()
    try:
        with zipfile.ZipFile(zip_stream) as z:
            excel_files = [f for f in z.namelist() if f.endswith(".xlsx") or f.endswith(".xls")]
            # Pega o maior arquivo Excel, que geralmente contém os dados principais
            target_file = sorted(excel_files, key=lambda x: z.getinfo(x).file_size, reverse=True)[0]
            with z.open(target_file) as f:
                df = pd.read_excel(f, engine="openpyxl")

        col_cod = next((c for c in df.columns if "Código do Município" in str(c)), None)
        col_pib = next((c for c in df.columns if "Produto Interno Bruto" in str(c) and "preços correntes" in str(c)), None)

        if not (col_cod and col_pib):
            print(f"   ❌ Colunas necessárias não encontradas: COD={col_cod}, PIB={col_pib}")
            return pd.DataFrame()

        df = df.dropna(subset=[col_cod, col_pib])
        df["pib_raw"] = pd.to_numeric(df[col_pib], errors="coerce")
        df["CD_MUN_7"] = df[col_cod].astype(str).str.strip().str[:7]
        df["UF_COD"] = df["CD_MUN_7"].str[:2].astype(int)

        result = df[df["UF_COD"].isin(UF_IDS_FILTRO)][["CD_MUN_7", "pib_raw"]]
        print(f"   ✅ {len(result)} registros de PIB processados.")
        return result
    except Exception as e:
        print(f"   ❌ Erro ao processar PIB: {e}")
        return pd.DataFrame()


def colorir_super_rapido(gdf):
    """Atribui cores às mesorregiões de forma rápida e sem conflitos visuais."""
    print("🎨 Colorindo mesorregiões...")
    try:
        # Dissolve para obter as geometrias das mesorregiões
        gdf_meso = gdf[["mesorregiao", "geometry"]].dissolve(by="mesorregiao")

        # Simplifica e bufferiza para encontrar vizinhos mais rapidamente
        # Projeta para um CRS métrico para simplificação e buffer
        gdf_simple = gdf_meso.to_crs(epsg=3857)
        gdf_simple["geometry"] = gdf_simple.simplify(tolerance=300).buffer(0).buffer(50.0)

        # Encontra vizinhos
        viz = gpd.sjoin(gdf_simple, gdf_simple, how="inner", predicate="intersects")

        # Se não houver vizinhos ou sjoin falhar, usa coloração simples
        if viz.empty or "index_right" not in viz.columns:
            color_map = {m: PALETA_CORES[i % len(PALETA_CORES)] for i, m in enumerate(gdf["mesorregiao"].unique())}
            return gdf["mesorregiao"].map(color_map), gdf_meso

        viz = viz[viz.index != viz["index_right"]] # Remove auto-interseções
        adj = {reg: set() for reg in gdf_meso.index}
        for a, row in viz.iterrows():
            b = row["index_right"]
            adj[a].add(b)
            adj[b].add(a)

        cores_regiao = {}
        # Colore começando pelas regiões com mais vizinhos para minimizar conflitos
        for reg in sorted(adj.keys(), key=lambda k: len(adj[k]), reverse=True):
            viz_cores = {cores_regiao[v] for v in adj[reg] if v in cores_regiao}
            for cor in PALETA_CORES:
                if cor not in viz_cores:
                    cores_regiao[reg] = cor
                    break
            if reg not in cores_regiao: # Caso todas as cores vizinhas já estejam ocupadas
                cores_regiao[reg] = PALETA_CORES[0] # Atribui a primeira cor como fallback

        return gdf["mesorregiao"].map(cores_regiao), gdf_meso
    except Exception as e:
        print(f"   ❌ Erro ao colorir mesorregiões: {e}")
        # Fallback para coloração simples em caso de erro
        color_map_fallback = {m: PALETA_CORES[i % len(PALETA_CORES)] for i, m in enumerate(gdf["mesorregiao"].unique())}
        return gdf["mesorregiao"].map(color_map_fallback), None


def fmt(val, t):
    """Formata valores numéricos para exibição."""
    if pd.isna(val) or np.isinf(val): return "N/D"
    val = float(val)
    if t == 'pop': return f"{int(val):,}".replace(",", ".")
    val *= 1000 # Convertendo de mil para unidade (PIB em mil reais)
    if val >= 1e9: return f"R$ {val/1e9:,.2f} bi".replace(",", "X").replace(".", ",").replace("X", ".")
    if val >= 1e6: return f"R$ {val/1e6:,.2f} mi".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ----------------------------------------------------------------------
# 3️⃣  FLUXO PRINCIPAL
# ----------------------------------------------------------------------
if __name__ == "__main__":
    print("🗺️  Baixando Malha Municipal 2024...")
    zip_stream = download_file_robust(URL_MUNICIPIOS, is_zip=True, nome_tipo="Malha")
    if not zip_stream:
        raise SystemExit("Falha no download da malha municipal. Encerrando.")

    # ✅ CORREÇÃO: Usando tempfile.TemporaryDirectory para extração e limpeza segura
    with tempfile.TemporaryDirectory() as temp_dir:
        with zipfile.ZipFile(zip_stream) as z:
            shps = [f for f in z.namelist() if f.endswith('.shp')]
            if not shps:
                raise RuntimeError("Nenhum arquivo .shp encontrado no ZIP da malha municipal.")
            z.extractall(temp_dir)
            shp_path = os.path.join(temp_dir, shps[0])
            gdf = gpd.read_file(shp_path)

    # ------------------------------------------------------------------
    # 3.1  Normalização e filtragem inicial do GeoDataFrame
    # ------------------------------------------------------------------
    gdf.columns = [c.upper() if c != 'geometry' else 'geometry' for c in gdf.columns]
    col_cd_mun = next(c for c in gdf.columns if 'CD_MUN' in c)
    col_cd_uf = next(c for c in gdf.columns if 'CD_UF' in c)
    col_nome_original = next(c for c in gdf.columns if 'NM_MUN' in c) # Identifica o nome original

    # ✅ CORREÇÃO: Renomear 'nome_municipio' e criar 'uf' mais cedo
    gdf = gdf.rename(columns={col_nome_original: 'nome_municipio'})
    gdf['uf'] = gdf[col_cd_uf].astype(int).map(CODIGOS_UF)

    gdf = gdf[gdf['uf'].isin(ESTADOS_FILTRO)].copy()
    gdf[col_cd_mun] = gdf[col_cd_mun].astype(str).str[:7]

    print(f"📊 Registros carregados da malha: {len(gdf)}")
    gdf = gdf.drop_duplicates(subset=[col_cd_mun])
    print(f"✅ Após remover duplicatas da malha: {len(gdf)} municípios únicos")

    # Debug para DF após filtragem inicial
    df_gdf_check = gdf[gdf['uf'] == 'DF']
    print(f"   DEBUG: DF no GDF após filtragem inicial: {df_gdf_check.shape[0]} registros")
    if not df_gdf_check.empty:
        print(f"   DEBUG: DF (primeiros 5): {df_gdf_check[['nome_municipio', 'uf', col_cd_mun]].head()}")
    else:
        print("   DEBUG: DF não encontrado no GDF após filtragem inicial.")


    # ------------------------------------------------------------------
    # 3.2  Integração de Mesorregiões
    # ------------------------------------------------------------------
    print("📑 Integrando Mesorregiões...")
    df_meso = pd.read_csv(ARQUIVO_CSV_MESO, sep=';', dtype=str).iloc[:, [0, 1]]
    df_meso.columns = ['CD_JOIN', 'mesorregiao']
    df_meso['CD_JOIN'] = df_meso['CD_JOIN'].str.strip().str[:7]
    gdf = gdf.merge(df_meso, left_on=col_cd_mun, right_on='CD_JOIN', how='left')
    gdf['mesorregiao'] = gdf['mesorregiao'].fillna('Desconhecida')

    # Debug para DF após merge de mesorregiões
    df_gdf_check = gdf[gdf['uf'] == 'DF']
    print(f"   DEBUG: DF no GDF após merge de mesorregiões: {df_gdf_check.shape[0]} registros")
    if not df_gdf_check.empty:
        print(f"   DEBUG: DF (primeiros 5) com mesorregião: {df_gdf_check[['nome_municipio', 'mesorregiao', col_cd_mun]].head()}")
    else:
        print("   DEBUG: DF não encontrado no GDF após merge de mesorregiões.")


    # ------------------------------------------------------------------
    # 3.3  Integração de ICMS
    # ------------------------------------------------------------------
    print("💰 Integrando ICMS do CSV...")
    if os.path.exists(CAMINHO_ICMS_CSV):
        try:
            df_icms = pd.read_csv(
                CAMINHO_ICMS_CSV,
                sep=';',
                encoding='utf-8-sig',
                dtype=str,
                skipinitialspace=True,
                on_bad_lines='skip'
            )

            if len(df_icms.columns) >= 4:
                df_icms.columns = ['codigo_ibge', 'municipio', 'uf_icms', 'icms_padrao'] + list(df_icms.columns[4:])
                df_icms['percentual_icms'] = pd.to_numeric(df_icms['icms_padrao'], errors='coerce')
                df_icms['CD_MUN_7'] = df_icms['codigo_ibge'].str.strip().str.zfill(7)
                df_icms = df_icms[['CD_MUN_7', 'percentual_icms']].dropna()

                gdf = gdf.merge(df_icms, left_on=col_cd_mun, right_on='CD_MUN_7', how='left', suffixes=('', '_icms'))
                print(f"   ✅ {len(df_icms)} registros de ICMS integrados")
            else:
                print(f"   ⚠️ CSV de ICMS tem menos de 4 colunas. Estrutura: {df_icms.columns.tolist()}")
                gdf['percentual_icms'] = np.nan
        except Exception as e:
            print(f"   ❌ Erro ao ler CSV de ICMS: {e}")
            gdf['percentual_icms'] = np.nan
    else:
        print(f"   ⚠️ Arquivo CSV de ICMS não encontrado em {CAMINHO_ICMS_CSV}")
        gdf['percentual_icms'] = np.nan

    # ------------------------------------------------------------------
    # 3.4  Integração de População e PIB
    # ------------------------------------------------------------------
    df_pop = fetch_populacao_real()
    df_pib = fetch_pib_real()

    if not df_pop.empty:
        gdf = gdf.merge(df_pop, left_on=col_cd_mun, right_on='CD_MUN_7', how='left', suffixes=('', '_pop'))
    else:
        gdf['populacao_raw'] = np.nan

    if not df_pib.empty:
        gdf = gdf.merge(df_pib, left_on=col_cd_mun, right_on='CD_MUN_7', how='left', suffixes=('', '_pib'))
    else:
        gdf['pib_raw'] = np.nan

    # ------------------------------------------------------------------
    # 3.5  Cálculo do ICMS estimado (PIB × percentual_icms / 100)
    # ------------------------------------------------------------------
    print("💵 Calculando ICMS estimado...")
    gdf['icms_estimado_raw'] = gdf.apply(
        lambda row: row['pib_raw'] * (row['percentual_icms'] / 100)
        if pd.notna(row['pib_raw']) and pd.notna(row['percentual_icms'])
        else np.nan,
        axis=1
    )

    print(f"📊 Total após merges: {len(gdf)}")
    gdf = gdf.drop_duplicates(subset=[col_cd_mun])
    print(f"✅ Após remover duplicatas pós-merge: {len(gdf)} municípios")

    # ------------------------------------------------------------------
    # 3.6  Colorização das mesorregiões
    # ------------------------------------------------------------------
    gdf['color'], gdf_meso_geom = colorir_super_rapido(gdf)

    # ------------------------------------------------------------------
    # 3.7  Agregação por mesorregião (PIB e ICMS)
    # ------------------------------------------------------------------
    print("📊 Calculando PIB e ICMS por mesorregião...")
    pib_meso = gdf.groupby('mesorregiao', dropna=False)['pib_raw'].sum(min_count=1).to_dict()
    icms_meso = gdf.groupby('mesorregiao', dropna=False)['icms_estimado_raw'].sum(min_count=1).to_dict()

    def fmt_pib_meso(meso):
        v = pib_meso.get(meso)
        return "N/D" if v is None or pd.isna(v) else fmt(v, "pib")

    def fmt_icms_meso(meso):
        v = icms_meso.get(meso)
        return "N/D" if v is None or pd.isna(v) else fmt(v, "pib")

    # ------------------------------------------------------------------
    # 3.8  Preparação final dos campos
    # ------------------------------------------------------------------
    # 'nome_municipio' e 'uf' já foram renomeados/criados mais cedo.
    # Apenas garante que o CRS esteja correto.
    gdf = gdf.to_crs(epsg=4326)

    # ------------------------------------------------------------------
    # 3.9  Exportação dos GeoJSON por UF
    # ------------------------------------------------------------------
    print("\n📦 Salvando GeoJSON por UF...")
    cols_geo = ["nome_municipio", "uf", "mesorregiao", col_cd_mun, "color", "geometry"]
    for uf in ESTADOS_FILTRO:
        gdf_uf = gdf[gdf["uf"] == uf].copy()
        gdf_uf = gdf_uf.drop_duplicates(subset=["nome_municipio"])
        out_path = os.path.join(OUTPUT_DIR, f"municipios_{uf}.geojson")
        gdf_uf[cols_geo].to_file(out_path, driver="GeoJSON")
        print(f"   ✅ {uf}: {len(gdf_uf)} municípios → {out_path}")

    # ------------------------------------------------------------------
    # 3.10  Geração do detalhes_municipios.json
    # ------------------------------------------------------------------
    print("\n📋 Gerando detalhes_municipios.json...")
    detalhes = {}
    for _, row in gdf.iterrows():
        cod = row[col_cd_mun]
        meso = row["mesorregiao"]
        detalhes[cod] = {
            "nome": row["nome_municipio"],
            "uf": row["uf"],
            "mesorregiao": meso,
            "populacao_raw": None if pd.isna(row.get("populacao_raw")) else int(row["populacao_raw"]),
            "pib_raw": None if pd.isna(row.get("pib_raw")) else float(row["pib_raw"]),
            "populacao": fmt(row.get("populacao_raw"), "pop") if not pd.isna(row.get("populacao_raw")) else "N/D",
            "pib": fmt(row.get("pib_raw"), "pib") if not pd.isna(row.get("pib_raw")) else "N/D",
            "pib_mesorregiao": fmt_pib_meso(meso),
            "percentual_icms": None if pd.isna(row.get("percentual_icms")) else float(row["percentual_icms"]),
            "icms_estimado": fmt(row.get("icms_estimado_raw"), "pib") if not pd.isna(row.get("icms_estimado_raw")) else "N/D",
            "icms_estimado_raw": None if pd.isna(row.get("icms_estimado_raw")) else float(row["icms_estimado_raw"]),
            "icms_mesorregiao": fmt_icms_meso(meso),
        }

    with open(os.path.join(OUTPUT_DIR, "detalhes_municipios.json"), "w", encoding="utf-8") as f:
        json.dump(detalhes, f, ensure_ascii=False, indent=2)

    # ------------------------------------------------------------------
    # 3.11  Limites estaduais (GeoJSON)
    # ------------------------------------------------------------------
    print("\n🗺️  Gerando limites_uf.geojson...")
    gdf_lim = gdf.dissolve(by="uf").reset_index()[["uf", "geometry"]]
    gdf_lim.to_file(os.path.join(OUTPUT_DIR, "limites_uf.geojson"), driver="GeoJSON")

    # ✅ NOVO: 3.12  Agregação de População e PIB por Estado
    # ------------------------------------------------------------------
    print("\n📊 Agregando População e PIB por Estado...")
    pop_estado = gdf.groupby("uf", dropna=False)["populacao_raw"].sum(min_count=1).to_dict()
    pib_estado = gdf.groupby("uf", dropna=False)["pib_raw"].sum(min_count=1).to_dict()

    detalhes_estados = {}
    for uf_sigla in ESTADOS_FILTRO:
        detalhes_estados[uf_sigla] = {
            "populacao_raw": None if pd.isna(pop_estado.get(uf_sigla)) else int(pop_estado.get(uf_sigla)),
            "populacao": fmt(pop_estado.get(uf_sigla), "pop") if not pd.isna(pop_estado.get(uf_sigla)) else "N/D",
            "pib_raw": None if pd.isna(pib_estado.get(uf_sigla)) else float(pib_estado.get(uf_sigla)),
            "pib": fmt(pib_estado.get(uf_sigla), "pib") if not pd.isna(pib_estado.get(uf_sigla)) else "N/D",
        }

    with open(os.path.join(OUTPUT_DIR, "detalhes_estados.json"), "w", encoding="utf-8") as f:
        json.dump(detalhes_estados, f, ensure_ascii=False, indent=2)
    print("   ✅ detalhes_estados.json gerado.")


    # ------------------------------------------------------------------
    # 4️⃣  Resumo final
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("✅ CONCLUÍDO!")
    print("=" * 60)
    print(f"\n📊 Total de municípios processados: {len(gdf)}")
    for uf in ESTADOS_FILTRO:
        print(f"   • {uf}: {len(gdf[gdf['uf'] == uf])}")
