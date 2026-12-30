-- =============================================================================
-- Consultas SQL e Views prontas (MySQL 8.0 - últimos 12 meses fechados)
--
-- Regras aplicadas:
--   - "Últimos 12 meses" = exatamente 12 meses de calendário fechados a partir
--     do último mês disponível de cada grupo (Gasolina/Etanol vs Diesel/GNV).
--   - Janela temporal semiaberta: data_coleta >= inicio AND data_coleta < fim_exclusivo.
--   - Divisões protegidas com NULLIF(denominador, 0).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1) Como o preço médio de cada combustível mudou mês a mês (últimos 12 meses)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_preco_medio_mensal AS
WITH base_grupos AS (
    SELECT
        p.*,
        CASE
            WHEN p.combustivel IN ('GASOLINA', 'GASOLINA ADITIVADA', 'ETANOL') THEN 'gasolina_etanol'
            ELSE 'diesel_gnv'
        END AS grupo_combustivel
    FROM precos_combustiveis_ba p
),
limites_por_grupo AS (
    SELECT
        grupo_combustivel,
        DATE_SUB(DATE_FORMAT(MAX(data_coleta), '%Y-%m-01'), INTERVAL 11 MONTH) AS janela_inicio,
        DATE_ADD(DATE_FORMAT(MAX(data_coleta), '%Y-%m-01'), INTERVAL 1 MONTH)  AS janela_fim_exclusivo,
        MAX(data_coleta) AS data_maxima_grupo
    FROM base_grupos
    GROUP BY grupo_combustivel
)
SELECT
    b.grupo_combustivel,
    b.semestre,
    b.ano_mes,
    b.combustivel,
    b.unidade_medida,
    ROUND(AVG(b.preco_venda), 2) AS preco_medio_reais,
    COUNT(*) AS qtd_coletas,
    l.janela_inicio AS periodo_inicio,
    l.data_maxima_grupo AS periodo_fim
FROM base_grupos b
JOIN limites_por_grupo l
    ON l.grupo_combustivel = b.grupo_combustivel
WHERE b.data_coleta >= l.janela_inicio
  AND b.data_coleta <  l.janela_fim_exclusivo
GROUP BY
    b.grupo_combustivel,
    b.semestre,
    b.ano_mes,
    b.combustivel,
    b.unidade_medida,
    l.janela_inicio,
    l.data_maxima_grupo
ORDER BY
    b.ano_mes,
    b.combustivel;


-- -----------------------------------------------------------------------------
-- 2) Quais municípios têm a gasolina comum mais cara e mais barata (12 meses)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_ranking_gasolina_municipios AS
WITH limite_gasolina AS (
    SELECT
        DATE_SUB(DATE_FORMAT(MAX(data_coleta), '%Y-%m-01'), INTERVAL 11 MONTH) AS janela_inicio,
        DATE_ADD(DATE_FORMAT(MAX(data_coleta), '%Y-%m-01'), INTERVAL 1 MONTH)  AS janela_fim_exclusivo,
        MAX(data_coleta) AS data_maxima
    FROM precos_combustiveis_ba
    WHERE combustivel = 'GASOLINA'
),
agregado AS (
    SELECT
        p.municipio,
        ROUND(AVG(p.preco_venda), 2) AS preco_medio_reais,
        MIN(p.preco_venda) AS preco_minimo,
        MAX(p.preco_venda) AS preco_maximo,
        COUNT(*) AS qtd_coletas,
        l.janela_inicio AS periodo_inicio,
        l.data_maxima AS periodo_fim
    FROM precos_combustiveis_ba p
    CROSS JOIN limite_gasolina l
    WHERE p.combustivel = 'GASOLINA'
      AND p.data_coleta >= l.janela_inicio
      AND p.data_coleta <  l.janela_fim_exclusivo
    GROUP BY p.municipio, l.janela_inicio, l.data_maxima
)
SELECT
    municipio,
    preco_medio_reais,
    preco_minimo,
    preco_maximo,
    qtd_coletas,
    ROW_NUMBER() OVER (ORDER BY preco_medio_reais DESC, municipio ASC) AS posicao_mais_cara,
    ROW_NUMBER() OVER (ORDER BY preco_medio_reais ASC, municipio ASC)  AS posicao_mais_barata,
    periodo_inicio,
    periodo_fim
FROM agregado
ORDER BY preco_medio_reais DESC, municipio ASC;


-- -----------------------------------------------------------------------------
-- 3) Em quais municípios o etanol compensa (preço médio <= 70% da gasolina)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_etanol_compensa_municipios AS
WITH limite_grupo AS (
    SELECT
        DATE_SUB(DATE_FORMAT(MAX(data_coleta), '%Y-%m-01'), INTERVAL 11 MONTH) AS janela_inicio,
        DATE_ADD(DATE_FORMAT(MAX(data_coleta), '%Y-%m-01'), INTERVAL 1 MONTH)  AS janela_fim_exclusivo,
        MAX(data_coleta) AS data_maxima
    FROM precos_combustiveis_ba
    WHERE combustivel IN ('GASOLINA', 'ETANOL')
),
medias_municipio AS (
    SELECT
        p.municipio,
        AVG(CASE WHEN p.combustivel = 'ETANOL'   THEN p.preco_venda END) AS media_etanol,
        AVG(CASE WHEN p.combustivel = 'GASOLINA' THEN p.preco_venda END) AS media_gasolina,
        SUM(CASE WHEN p.combustivel = 'ETANOL'   THEN 1 ELSE 0 END) AS qtd_coletas_etanol,
        SUM(CASE WHEN p.combustivel = 'GASOLINA' THEN 1 ELSE 0 END) AS qtd_coletas_gasolina,
        l.janela_inicio AS periodo_inicio,
        l.data_maxima AS periodo_fim
    FROM precos_combustiveis_ba p
    CROSS JOIN limite_grupo l
    WHERE p.combustivel IN ('GASOLINA', 'ETANOL')
      AND p.data_coleta >= l.janela_inicio
      AND p.data_coleta <  l.janela_fim_exclusivo
    GROUP BY p.municipio, l.janela_inicio, l.data_maxima
)
SELECT
    municipio,
    ROUND(media_etanol, 2) AS preco_medio_etanol,
    ROUND(media_gasolina, 2) AS preco_medio_gasolina,
    ROUND((media_etanol / NULLIF(media_gasolina, 0)) * 100.0, 2) AS relacao_percentual,
    CASE
        WHEN (media_etanol / NULLIF(media_gasolina, 0)) <= 0.70 THEN 'Sim'
        ELSE 'Não'
    END AS etanol_compensa,
    qtd_coletas_etanol,
    qtd_coletas_gasolina,
    periodo_inicio,
    periodo_fim
FROM medias_municipio
WHERE media_etanol IS NOT NULL
  AND media_gasolina IS NOT NULL
ORDER BY relacao_percentual ASC, municipio ASC;
