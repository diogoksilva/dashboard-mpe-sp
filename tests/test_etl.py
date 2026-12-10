import unittest

import pandas as pd

from src.etl import config
from src.etl.transform import agregar
from src.etl.utils import categoria_pequeno_negocio, normaliza_nome, secao_cnae


class TestSecaoCnae(unittest.TestCase):
    def test_faixas_de_divisao(self):
        cnaes = pd.Series(["0111301", "4763602", "4120400", "8599699", "1412601", "9700500"])
        self.assertEqual(secao_cnae(cnaes).tolist(), ["A", "G", "F", "P", "C", "T"])

    def test_cnae_sem_zero_a_esquerda_e_vazio(self):
        # A RFB às vezes perde o zero à esquerda ("111301" = 0111301).
        cnaes = pd.Series(["111301", None, "0400000"])
        resultado = secao_cnae(cnaes)
        self.assertEqual(resultado.iloc[0], "A")
        self.assertTrue(resultado.iloc[1:].isna().all())  # vazio e divisão 04 inexistente

    def test_todas_as_divisoes_das_secoes_sao_unicas(self):
        divisoes = [d for _, ini, fim, _ in config.SECOES_CNAE for d in range(ini, fim + 1)]
        self.assertEqual(len(divisoes), len(set(divisoes)))


class TestCategoria(unittest.TestCase):
    def test_mei_tem_prioridade_sobre_porte(self):
        porte = pd.Series(["01", "01", "03", "05", "00", "01"])
        mei = pd.Series(["S", "N", "N", "N", None, None])
        resultado = categoria_pequeno_negocio(porte, mei)
        self.assertEqual(resultado.iloc[:3].tolist(), [config.MEI, config.ME, config.EPP])
        self.assertTrue(resultado.iloc[3:5].isna().all())  # demais e não informado ficam de fora
        self.assertEqual(resultado.iloc[5], config.ME)  # sem registro no Simples


class TestAgregar(unittest.TestCase):
    def test_conta_estabelecimentos_e_exige_codigo_ibge(self):
        base = pd.DataFrame(
            {
                "cnpj_basico": ["1", "1", "2", "3"],
                "municipio_rfb": ["7107", "6929", "7107", "7107"],
                "cnae_fiscal_principal": ["4763602", "4763602", "8599699", "4120400"],
                "porte": ["01", "01", "03", "05"],
                "opcao_mei": ["S", "S", "N", "N"],
            }
        )
        depara = pd.DataFrame(
            {"codigo_municipio_rfb": ["7107", "6929"], "code_muni": ["3550308", "3541406"]}
        )
        agregado = agregar(base, depara)
        # Matriz e filial da mesma empresa contam uma vez em cada município; porte 05 sai.
        self.assertEqual(agregado["estabelecimentos"].sum(), 3)
        self.assertEqual(set(agregado["code_muni"]), {"3550308", "3541406"})

        with self.assertRaises(ValueError):
            agregar(base, depara.iloc[:1])


class TestNomes(unittest.TestCase):
    def test_normaliza_acentos_e_hifen(self):
        self.assertEqual(normaliza_nome("Biritiba-Mirim"), normaliza_nome("BIRITIBA MIRIM"))
        self.assertEqual(normaliza_nome("São Paulo"), "SAO PAULO")


if __name__ == "__main__":
    unittest.main()
