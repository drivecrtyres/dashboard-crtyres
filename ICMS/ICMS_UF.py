import requests
import pandas as pd
import sys

# Mapeamento Sigla -> ID IBGE
ESTADOS_ID = {
    'RO': 11, 'AC': 12, 'AM': 13, 'RR': 14, 'PA': 15, 'AP': 16, 'TO': 17,
    'MA': 21, 'PI': 22, 'CE': 23, 'RN': 24, 'PB': 25, 'PE': 26, 'AL': 27,
    'SE': 28, 'BA': 29, 'MG': 31, 'ES': 32, 'RJ': 33, 'SP': 35, 'PR': 41,
    'SC': 42, 'RS': 43, 'MS': 50, 'MT': 51, 'GO': 52, 'DF': 53
}

def consultar_vab_municipios(uf_sigla):
    uf_id = ESTADOS_ID.get(uf_sigla)
    if not uf_id:
        print("Estado inválido.")
        return None

    print(f"Consultando dados econômicos (VAB) do IBGE para {uf_sigla}...")
    print("Isso pode levar alguns segundos dependendo do tamanho do estado...")

    # API SIDRA - Tabela 5938 (PIB a preços correntes)
    # Variável 37 = Valor Adicionado Bruto a preços correntes
    # Classificação N6 (Município) dentro do N3 (Estado)
    url = (
        f"https://servicodados.ibge.gov.br/api/v3/agregados/5938/periodos/last/"
        f"variaveis/37?localidades=N6[N3:{uf_id}]"
    )

    try:
        response = requests.get(url)
        response.raise_for_status()
        data = response.json()
        
        # O retorno da API SIDRA é aninhado. Precisamos extrair os valores.
        resultados = []
        serie = data[0]['resultados'][0]['series']

        for item in serie:
            municipio_nome = item['localidade']['nome']
            # O valor vem como string numérica (ex: "123456"). Converter para float.
            try:
                valor = float(item['serie']['2021']) # 2021 ou 'last' dependendo da resposta
            except KeyError:
                # Pega o valor da única chave de ano disponível (last)
                chave_ano = list(item['serie'].keys())[0]
                valor = float(item['serie'][chave_ano]) if item['serie'][chave_ano] != '...' else 0.0

            resultados.append({
                'Município': municipio_nome,
                'VAB (R$ x1000)': valor  # O IBGE geralmente entrega em mil reais
            })

        # Criar DataFrame
        df = pd.DataFrame(resultados)
        
        # Ordenar do maior para o menor (Ranking de Importância)
        df = df.sort_values(by='VAB (R$ x1000)', ascending=False).reset_index(drop=True)
        
        # Adicionar coluna de % de participação no estado
        total_estado = df['VAB (R$ x1000)'].sum()
        df['Participação (%)'] = (df['VAB (R$ x1000)'] / total_estado) * 100
        
        return df

    except Exception as e:
        print(f"Erro na consulta: {e}")
        return None

def main():
    print("--- Ranking de Atividade Econômica (Proxy VAF/VAB) ---")
    uf_input = input("Digite a sigla do estado (ex: MG, SP, SC): ").strip().upper()

    df_resultado = consultar_vab_municipios(uf_input)

    if df_resultado is not None:
        print("\n" + "="*60)
        print(f"TOP 10 MUNICÍPIOS COM MAIOR ATIVIDADE EM {uf_input}")
        print("="*60)
        
        # Formatar para exibição
        pd.options.display.float_format = '{:,.2f}'.format
        print(df_resultado.head(10).to_string(index=False))
        
        print("-" * 60)
        arquivo_saida = f"vab_{uf_input}.csv"
        df_resultado.to_csv(arquivo_saida, index=False, sep=';', decimal=',')
        print(f"\nRelatório completo salvo em: {arquivo_saida}")
        print("(Abra o CSV no Excel para ver todos os municípios)")

if __name__ == "__main__":
    main()