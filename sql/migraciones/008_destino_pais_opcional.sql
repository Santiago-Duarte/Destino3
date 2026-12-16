-- 008: el país del destino deja de ser obligatorio.
-- Se conserva NOT NULL y se usa cadena vacía para que el índice único
-- siga funcionando sin tratar con NULL.
-- Idempotente: se puede aplicar más de una vez sin error.

ALTER TABLE destinos
    ALTER COLUMN pais SET DEFAULT '';
