import requests
import pandas as pd

def gerar_csv_icms():
    # 31: MG, 32: ES, 52: GO
    estados = [31, 32, 52]
    
    # CNAEs de exemplo (você pode adicionar outros nesta lista)
    lista_cnaes = ['4520', '4530', '4711', '0111', '0115']
    
    dados_totais = []

    print("A aceder à API do IBGE...")
    for uf in estados:
        # Consulta a API de Localidades para obter municípios e mesorregiões
        url = f"https://servicodados.ibge.gov.br/api/v1/localidades/estados/{uf}/municipios"
        response = requests.get(url)
        
        if response.status_code == 200:
            municipios = response.json()
            for mun in municipios:
                cod_ibge = mun['id']
                nome_meso = mun['microrregiao']['mesorregiao']['nome']
                
                # Para cada município, associa os CNAEs da lista
                for cnae in lista_cnaes:
                    dados_totais.append({
                        'codigo_ibge': cod_ibge,
                        'cnae_fiscal': cnae,
                        'mesorregiao': nome_meso
                    })
        else:
            print(f"Erro ao consultar UF {uf}")

    # Cria o DataFrame
    df = pd.DataFrame(dados_totais)

    # Salva no formato solicitado
    nome_arquivo = 'empresas_cnae.csv'
    df.to_csv(nome_arquivo, sep=';', index=False, encoding='utf-8')
    
    print(f"✅ Arquivo '{nome_arquivo}' gerado com sucesso!")
    print(f"Total de linhas: {len(df)}")

if __name__ == "__main__":
    gerar_csv_icms()