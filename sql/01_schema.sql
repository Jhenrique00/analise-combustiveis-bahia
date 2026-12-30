-- =============================================================================
-- Schema do banco MySQL 8.0 (combustiveis_bahia)
-- Tabelas:
--   1) precos_combustiveis_ba : dados limpos de combustíveis na Bahia
--   2) arquivos_carregados    : controle de arquivos da ANP já importados
-- =============================================================================

CREATE TABLE IF NOT EXISTS precos_combustiveis_ba (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    semestre        VARCHAR(7)     NOT NULL, -- Ex.: 2026-S1
    ano             SMALLINT       NOT NULL, -- Ex.: 2026
    ano_mes         CHAR(7)        NOT NULL, -- Ex.: 2026-01
    data_coleta     DATE           NOT NULL,
    municipio       VARCHAR(100)   NOT NULL,
    nome_posto      VARCHAR(150)   NOT NULL,
    cnpj_posto      VARCHAR(20)    NOT NULL,
    bandeira        VARCHAR(60)    NOT NULL,
    combustivel     VARCHAR(40)    NOT NULL,
    preco_venda     DECIMAL(10, 3) NOT NULL,
    unidade_medida  VARCHAR(20)    NOT NULL,
    CONSTRAINT chk_preco_positivo CHECK (preco_venda > 0),
    UNIQUE KEY uq_coleta_posto_combustivel_data (cnpj_posto, combustivel, data_coleta),
    INDEX idx_precos_ba_data_coleta (data_coleta),
    INDEX idx_precos_ba_combustivel_data (combustivel, data_coleta),
    INDEX idx_precos_ba_municipio (municipio)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


CREATE TABLE IF NOT EXISTS arquivos_carregados (
    id                  BIGINT AUTO_INCREMENT PRIMARY KEY,
    url_arquivo         VARCHAR(500) NOT NULL,
    tipo_arquivo        VARCHAR(20)  NOT NULL, -- 'semestral' ou 'mensal'
    periodo_ref         VARCHAR(10)  NOT NULL, -- Ex.: '2026-S1' ou '2026-11'
    grupo_combustivel   VARCHAR(30)  NOT NULL, -- 'automotivos', 'gasolina-etanol' ou 'diesel-gnv'
    qtd_linhas_ba       INT          NOT NULL,
    carregado_em        TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_qtd_nao_negativa CHECK (qtd_linhas_ba >= 0),
    UNIQUE KEY uq_url_arquivo (url_arquivo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
