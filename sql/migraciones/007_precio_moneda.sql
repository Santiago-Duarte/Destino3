-- 007: precio total, moneda y metadatos de la tarifa.
-- Idempotente: se puede aplicar más de una vez sin error.

ALTER TABLE hospedajes
    ADD COLUMN IF NOT EXISTS precio_total NUMERIC(14, 2),
    ADD COLUMN IF NOT EXISTS moneda VARCHAR(3),
    ADD COLUMN IF NOT EXISTS precio_con_impuestos BOOLEAN,
    ADD COLUMN IF NOT EXISTS precio_estimado BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS precio_noches SMALLINT,
    ADD COLUMN IF NOT EXISTS precio_consultado_en TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS estrellas SMALLINT,
    ADD COLUMN IF NOT EXISTS desayuno_incluido BOOLEAN,
    ADD COLUMN IF NOT EXISTS tipo_detallado VARCHAR(20),
    ADD COLUMN IF NOT EXISTS reviews INT;

-- COP necesita más enteros que los 8 que deja DECIMAL(10,2).
ALTER TABLE hospedajes
    ALTER COLUMN precio_noche TYPE NUMERIC(14, 2);

-- Las filas anteriores siempre se consultaron en USD (estaba fijo en el código).
UPDATE hospedajes
SET moneda = 'USD'
WHERE moneda IS NULL
  AND (precio_noche IS NOT NULL OR precio_total IS NOT NULL);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'hospedajes_moneda_formato'
    ) THEN
        ALTER TABLE hospedajes
            ADD CONSTRAINT hospedajes_moneda_formato
            CHECK (moneda ~ '^[A-Z]{3}$');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'hospedajes_precio_noche_no_negativo'
    ) THEN
        ALTER TABLE hospedajes
            ADD CONSTRAINT hospedajes_precio_noche_no_negativo
            CHECK (precio_noche IS NULL OR precio_noche >= 0);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'hospedajes_precio_total_no_negativo'
    ) THEN
        ALTER TABLE hospedajes
            ADD CONSTRAINT hospedajes_precio_total_no_negativo
            CHECK (precio_total IS NULL OR precio_total >= 0);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'hospedajes_precio_noches_positivo'
    ) THEN
        ALTER TABLE hospedajes
            ADD CONSTRAINT hospedajes_precio_noches_positivo
            CHECK (precio_noches IS NULL OR precio_noches > 0);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'hospedajes_estrellas_rango'
    ) THEN
        ALTER TABLE hospedajes
            ADD CONSTRAINT hospedajes_estrellas_rango
            CHECK (estrellas IS NULL OR estrellas BETWEEN 1 AND 5);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'hospedajes_reviews_no_negativo'
    ) THEN
        ALTER TABLE hospedajes
            ADD CONSTRAINT hospedajes_reviews_no_negativo
            CHECK (reviews IS NULL OR reviews >= 0);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'hospedajes_tipo_detallado_valido'
    ) THEN
        ALTER TABLE hospedajes
            ADD CONSTRAINT hospedajes_tipo_detallado_valido
            CHECK (tipo_detallado IS NULL OR tipo_detallado IN (
                'hotel', 'resort', 'hostal', 'apartamento',
                'bnb', 'motel', 'airbnb', 'otro'
            ));
    END IF;
END $$;