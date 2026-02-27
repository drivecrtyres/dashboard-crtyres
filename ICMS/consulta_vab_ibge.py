import requests
import pandas as pd
import time
import json

# --- CONFIGURAÇÃO ---

# Ano base dos dados econômicos do IBGE (PIB Municipal)
ANO_BASE = "2021"

# Tabela de Alíquotas Internas Padrão de ICMS (Estimativa 2024/2025)
ALIQUOTAS_ICMS = {
    'AC': 19.0, 'AL': 19.0, 'AM': 20.0, 'AP': 18.0, 'BA': 20.5,
    'CE': 20.0, 'DF': 20.0, 'ES': 17.0, 'GO': 19.0, 'MA': 22.0,
    'MG': 18.0, 'MS': 17.0, 'MT': 17.0, 'PA': 19.0, 'PB': 20.0,
    'PE': 20.5, 'PI': 21.0, 'PR': 19.5, 'RJ': 22.0, 'RN': 20.0,
    'RO': 17.5, 'RR': 20.0, 'RS': 17.0, 'SC': 17.0, 'SE': 19.0,
    'SP': 18.0, 'TO': 20.0
}

# IDs dos Estados no IBGE
ESTADOS_ID = {
    'AC': 12, 'AL': 27, 'AM': 13, 'AP': 16, 'BA': 29, 'CE': 23, 'DF': 53,
    'ES': 32, 'GO': 52, 'MA': 21, 'MG': 31, 'MS': 50, 'MT': 51, 'PA': 15,
    'PB': 25, 'PE': 26, 'PI': 22, 'PR': 41, 'RJ': 33, 'RN': 24, 'RO': 11,
    'RR': 14, 'RS': 43, 'SC': 42, 'SE': 28, 'SP': 35, 'TO': 17
}

def obter_municipios_estado(uf_id):
    """Obtém a lista básica de municípios (ID e Nome)"""
    url = f"https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf_id}/municipios"
    try:
        response = requests.get(url, timeout=20)
        return response.json()
    except:
        return []

def consultar_vab_lote(lista_ids):
    """Consulta o VAB no SIDRA para um grupo de IDs de municípios"""
    ids_concatenados = ",".join([str(m) for m in lista_ids])
    
    # URL da API SIDRA
    url = (f"https://servicodados.ibge.gov.br/api/v3/agregados/5938/periodos/{ANO_BASE}/"
           f"variaveis/37?localidades=N6[{ids_concatenados}]")
    
    try:
        response = requests.get(url, timeout=30)
        if response.status_code != 200: return {}
        
        data = response.json()
        if not data: return {}

        serie = data[0]['resultados'][0]['series']
        
        # Cria um dicionário { "ID_IBGE": VALOR_VAB }
        mapa_resultados = {}
        for item in serie:
            cod_ibge = item['localidade']['id']
            valor_str = item['serie'].get(ANO_BASE)
            
            # Tratamento de dados nulos/sigilosos
            if valor_str and valor_str not in ['-', '...', 'X', None]:
                mapa_resultados[str(cod_ibge)] = float(valor_str)
            else:
                mapa_resultados[str(cod_ibge)] = 0.0
                
        return mapa_resultados
    except:
        return {}

def main():
    print(f"--- INICIANDO CONSOLIDAÇÃO NACIONAL (Base: {ANO_BASE}) ---")
    
    # Lista única que guardará todos os ~5570 municípios
    dados_consolidados = []
    
    start_time = time.time()

    # Itera sobre cada estado
    for sigla, uf_id in ESTADOS_ID.items():
        print(f"Processando {sigla}...", end=" ")
        
        # 1. Pega lista de cidades
        municipios = obter_municipios_estado(uf_id)
        total_mun = len(municipios)
        
        if total_mun == 0:
            print("Erro (Sem dados).")
            continue

        # 2. Define Alíquota
        aliquota_uf = ALIQUOTAS_ICMS.get(sigla, 0.0)
        
        # 3. Processa em lotes de 100
        lote_size = 100
        for i in range(0, total_mun, lote_size):
            lote_objetos = municipios[i : i + lote_size]
            lote_ids = [m['id'] for m in lote_objetos]
            
            # Consulta VAB
            vab_map = consultar_vab_lote(lote_ids)
            
            # Monta o objeto final para cada cidade
            for cidade in lote_objetos:
                cid_id = str(cidade['id'])
                
                dados_consolidados.append({
                    'codigo_ibge': cid_id,
                    'municipio': cidade['nome'],
                    'uf': sigla,
                    'icms_padrao': aliquota_uf,
                    'vab_economico': vab_map.get(cid_id, 0.0)
                })
            
            # Pequeno delay para não sobrecarregar API
            time.sleep(0.2)
            
        print(f"OK ({total_mun} cidades)")

    print("-" * 50)
    print(f"Total coletado: {len(dados_consolidados)} municípios.")
    print("Gerando arquivos finais...")

    # --- GERAÇÃO DOS ARQUIVOS ---
    
    df = pd.DataFrame(dados_consolidados)
    
    # Ordenar: Primeiro por Estado, depois pelo VAB (do mais rico pro mais pobre)
    df = df.sort_values(by=['uf', 'vab_economico'], ascending=[True, False])

    # 1. Arquivo CSV Único
    arquivo_csv = "BRASIL_DADOS_COMPLETOS.csv"
    # sep=';' e decimal=',' para abrir direto no Excel PT-BR
    df.to_csv(arquivo_csv, index=False, sep=';', decimal=',', encoding='utf-8-sig')
    
    # 2. Arquivo JSON Único
    arquivo_json = "BRASIL_DADOS_COMPLETOS.json"
    # orient='records' cria uma lista de objetos [{}, {}, {}]
    df.to_json(arquivo_json, orient='records', indent=4, force_ascii=False)

    end_time = time.time()
    print(f"\nSUCESSO!")
    print(f"Tempo total: {int(end_time - start_time)} segundos")
    print(f"Arquivos gerados na pasta atual:\n -> {arquivo_csv}\n -> {arquivo_json}")

if __name__ == "__main__":
    main()