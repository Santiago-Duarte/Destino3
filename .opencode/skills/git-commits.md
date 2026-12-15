# Skill: Git Commits con Buenas Prácticas

## Propósito
Esta skill define el proceso estricto para crear commits que **expliquen qué cambió en términos de negocio/usuario**, no solo en términos técnicos. Cada commit debe ser atómico, reversible y comprensible en `git log --oneline`.

---

## Reglas de Oro (Obligatorias)

### 1. Un commit = Un cambio lógico completo
- **NO** mezcles migraciones + modelos + servicios + tests en un solo commit
- **SÍ** agrupa: todo lo que se necesita para que ese cambio funcione (código + tests + docs)
- Pregunta: "Si revierto este commit, ¿el sistema sigue consistente?"

### 2. Mensaje en español, Conventional Commits, orientado a usuario
```
<tipo>(<alcance>): <qué cambió para el usuario>

- Detalle 1 (por qué importa)
- Detalle 2 (qué comportamiento nuevo hay)
```

**Ejemplos:**
```
feat(busqueda): añadir filtro de distancia máxima desde un punto de referencia
- El usuario puede escribir "hoteles a menos de 1 km del metro"
- Se geocodifica el punto y se descartan hoteles fuera del radio
```

```
fix(gemini): respetar retryDelay de la API al agotar cuota (429)
- Antes esperaba tiempo fijo; ahora usa lo que pide Google
- Rota a modelos de respaldo configurables
- Corta a los 120 s con mensaje claro
```

### 3. Tipos permitidos
| Tipo | Cuándo usar |
|------|-------------|
| `feat` | Nueva capacidad visible para el usuario |
| `fix` | Corrige comportamiento incorrecto |
| `refactor` | Reorganiza código sin cambiar comportamiento |
| `test` | Añade/mejora tests (sin código de producción) |
| `docs` | Solo documentación |
| `chore` | Tooling, deps, CI, configs menores |
| `style` | Formato, imports, sin lógica |

### 4. Pasos estrictos antes de cada commit

```
1. git status                    → ve qué cambió
2. git diff <archivos>           → revisa CADA diff línea a línea
3. Pregunta: "¿Esto es UN cambio lógico o son varios?"
4. Si son varios → separa en múltiples commits (git add -p)
5. Ejecuta tests: pytest -q && ruff check . && mypy src
6. Solo si TODO pasa → git add <archivos_del_cambio_lógico>
7. git commit -m "<mensaje_con_formato_arriba>"
8. git log --oneline -1          → verifica que se vea bien
```

### 5. Qué NO hacer
- ❌ `git add .` a ciegas
- ❌ Commits "wip", "fix", "update", "cambios varios"
- ❌ Commits que rompen tests o lint
- ❌ Mezclar refactor + feature + fix en uno
- ❌ Mensajes en inglés si el proyecto usa español

---

## Flujo de trabajo al invocar esta skill

Cuando el usuario diga **"Dale"** (o invoque la skill), el agente DEBE:

1. **Ejecutar `git status -sb` y `git diff --stat`** para ver el panorama
2. **Leer TODOS los diffs** (`git diff <archivo>`) antes de decidir agrupación
3. **Proponer al usuario** la división en commits (cuántos, qué archivos cada uno, mensaje propuesto)
4. **Esperar confirmación** del usuario antes de ejecutar cualquier `git add`/`git commit`
5. **Ejecutar tests completos** antes de cada commit
6. **Hacer push al final** solo si el usuario lo pide explícitamente

---

## Plantilla de mensaje de commit

```bash
git commit -m "$(cat <<'MSG'
<tipo>(<alcance>): <resumen en una línea, imperativo, español>

- Qué cambió para el usuario (no cómo se implementó)
- Por qué importa / qué problema resuelve
- Referencia a issue si aplica
MSG
)"
```

---

## Checklist de validación (antes de `git commit`)

- [ ] Tests pasan (`pytest -q`)
- [ ] Lint limpio (`ruff check .`)
- [ ] Tipos OK (`mypy src`)
- [ ] Mensaje sigue Conventional Commits en español
- [ ] Alcance (`<alcance>`) es un módulo/feature reconocible
- [ ] Resumen dice **qué** cambió, no **cómo**
- [ ] Commit es atómico (reversible sin efectos colaterales)

---

## Ejemplo de división correcta (Fase 2 - Distancias)

| Commit | Archivos | Mensaje |
|--------|----------|---------|
| 1 | `sql/migraciones/004-006.sql`, `sql/schema.sql` | `feat(db): añadir coordenadas a hoteles y destinos + punto de referencia` |
| 2 | `src/models/destino.py`, `src/models/hospedaje.py`, `src/models/busqueda.py` | `feat(modelos): exponer lat/lon y distancia máxima en la especificación` |
| 3 | `src/services/distancias.py`, `src/services/geocodificador.py` | `feat(servicios): haversine + geocodificación Nominatim con caché y rate-limit` |
| 4 | `src/repositories/destino_repository.py`, `src/repositories/hospedaje_repository.py` | `feat(repos): persistir y leer coordenadas; upsert conserva GPS previo` |
| 5 | `src/orchestrator/orquestador_integracion.py` | `feat(orquestador): calcular distancias, filtrar por radio y guardar punto usado` |
| 6 | `src/services/buscador_serpapi.py`, `src/services/evaluador_ia.py`, `src/services/interpretador_ia.py` | `feat(ia): pasar distancias al prompt y extraer radio/punto de la frase` |
| 7 | `src/main.py`, `src/cli/prompts.py`, `src/config/settings.py` | `feat(cli): mostrar distancia/tiempos por hotel y distancia máxima en resumen` |
| 8 | `test/` | `test(distancias): cubrir haversine, geocodificador, repos, orquestador, IA, CLI` |
| 9 | `README.md`, `docs/roadmap.md` | `docs: documentar distancias verificables y actualizar roadmap Fase 2` |

---

## Recordatorio para el agente

> **Si no estás seguro de cómo dividir, PREGUNTA al usuario.**  
> Mejor 10 commits claros que 1 commit confuso.  
> El historial de git lo leen personas, no máquinas.