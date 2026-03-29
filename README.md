# Causa Sabag Montiel — Grafo de Conocimiento

Grafo de conocimiento (Knowledge Graph) construido a partir de las transcripciones del juicio oral de la **Causa Sabag Montiel** (atentado contra Cristina Fernández de Kirchner, 1 de septiembre de 2022), tramitado en el Tribunal Oral en lo Criminal Federal N°6.

## Estructura del proyecto

```
causas-graph/
├── graph-bdd/                  # Pipeline de extracción y gestión de Neo4j
│   ├── kg_build_causa_sabag.py # Pipeline principal: SRT → KG → Neo4j
│   ├── constants.py            # Entidades, relaciones y prompt de extracción
│   ├── neo4j_manage.py         # Backup, restore y borrado de la base
│   ├── cleanup_neo4j.py        # Limpieza de nodos duplicados y labels
│   ├── dedup_neo4j.py          # Deduplicación de nodos
│   ├── merge_nodes_neo4j.py    # Merge manual de nodos
│   ├── docker-compose.yml      # Neo4j en Docker
│   └── .env.example            # Template de variables de entorno
├── neo4j-graph-explorer/       # Frontend web para explorar el grafo
├── output-causa-sabag/         # Transcripciones SRT de las audiencias
└── README.md
```

## Requisitos previos

- **Python 3.10+**
- **Node.js 18+** (para el frontend)
- **Docker** y **Docker Compose**
- **CUDA** (opcional, para embeddings en GPU)
- Cuenta de **Azure OpenAI** con un deployment activo

## 1. Levantar Neo4j

```bash
cd graph-bdd
docker compose up -d
```

Esto inicia Neo4j Community 5 con APOC habilitado:
- **Browser UI:** http://localhost:7474
- **Bolt:** bolt://localhost:7687
- **Credenciales:** `neo4j` / la password configurada en `.env`

> **Nota:** Configurá `NEO4J_AUTH` en tu `.env` antes de levantar el container (por defecto: `neo4j/changeme`).

Verificar que esté corriendo:

```bash
docker compose ps
```

## 2. Configurar el entorno Python

```bash
cd graph-bdd
python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux/Mac
source .venv/bin/activate

pip install -r requirements.txt
```

### Variables de entorno

```bash
cd graph-bdd
cp .env.example .env
```

Editar `.env` y completar **todas** las variables requeridas:

```env
# Azure OpenAI (obligatorio para el pipeline)
AZURE_OPENAI_API_KEY=tu-api-key
AZURE_OPENAI_ENDPOINT=https://tu-recurso.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT_NAME=gpt-5-mini

# Neo4j (debe coincidir con NEO4J_AUTH del docker-compose)
NEO4J_PASSWORD=tu-password
NEO4J_AUTH=neo4j/tu-password
```

> `NEO4J_AUTH` es usado por Docker para inicializar la base. `NEO4J_PASSWORD` es usado por los scripts Python para conectarse. Ambos deben tener la misma password.

## 3. Opción A — Restaurar un backup existente

Si ya tenés un backup en `graph-bdd/backups/`, podés restaurarlo directamente sin ejecutar el pipeline:

```bash
cd graph-bdd

# Listar backups disponibles
python neo4j_manage.py list

# Restaurar el más reciente
python neo4j_manage.py restore

# O restaurar uno específico
python neo4j_manage.py restore backups/neo4j_backup_20260328_164424.json
```

> **Nota:** `restore` borra la base actual antes de restaurar.

## 3. Opción B — Ejecutar el pipeline completo

Esto lee los archivos SRT de `output-causa-sabag/`, extrae entidades y relaciones con Azure OpenAI, y los almacena en Neo4j.

```bash
cd graph-bdd

# Verificar qué documentos se procesarían (sin llamar a la API)
python kg_build_causa_sabag.py --dry-run

# Ejecutar el pipeline
python kg_build_causa_sabag.py
```

El pipeline:
1. Parsea los archivos `.srt` en documentos
2. Divide cada documento en chunks de ~4096 caracteres
3. Envía cada chunk a Azure OpenAI para extraer triplets (entidad → relación → entidad)
4. Almacena los triplets en Neo4j
5. Guarda un checkpoint en `processed_docs.json` después de cada documento

Si el proceso se interrumpe, al reiniciarlo continúa desde donde quedó.

### Parámetros ajustables

| Variable de entorno | Default | Descripción |
|---|---|---|
| `KG_BATCH_SIZE` | 4 | Documentos por batch inicial |
| `CIRCUIT_BREAKER_WINDOW` | 5 | Fallos consecutivos antes de parar |

## 4. Gestión de la base de datos

```bash
cd graph-bdd

# Crear un backup
python neo4j_manage.py backup

# Borrar toda la base (crea backup automático)
python neo4j_manage.py delete

# Restaurar
python neo4j_manage.py restore

# Listar backups
python neo4j_manage.py list
```

## 5. Scripts de limpieza

```bash
# Merge de nodos duplicados y limpieza de labels internos
python cleanup_neo4j.py
python cleanup_neo4j.py --dry-run    # solo reportar

# Deduplicación de nodos
python dedup_neo4j.py
```

## 6. Frontend — Graph Explorer

Aplicación web para explorar y visualizar el grafo interactivamente.

```bash
cd neo4j-graph-explorer

npm install

# Desarrollo
npm run dev
# → http://localhost:3000

# Build para producción
npm run build
npm run preview
```

### Funcionalidades

- Visualización interactiva del grafo con neovis.js
- Consultas Cypher predefinidas (contradicciones, corroboraciones, evidencia, etc.)
- Filtrado por tipo de entidad
- Búsqueda por nombre de nodo
- Panel de detalle al seleccionar un nodo
- Doble click para expandir relaciones de un nodo

## Consultas Cypher útiles

```cypher
-- Todo el grafo (limitado)
MATCH (n)-[r]->(m) RETURN n, r, m LIMIT 300

-- Contradicciones entre testimonios
MATCH (a)-[r:CONTRADICE_A]->(b) RETURN a, r, b

-- Corroboraciones entre testimonios
MATCH (a)-[r:CORROBORA_A]->(b) RETURN a, r, b

-- Contradicciones y corroboraciones con justificación
MATCH (a)-[r:CONTRADICE_A|CORROBORA_A]->(b)
WHERE r.justificacion IS NOT NULL
RETURN a.id, type(r), r.justificacion, b.id

-- Conteo de relaciones por tipo
MATCH ()-[r]->() RETURN type(r), count(r) ORDER BY count(r) DESC

-- Nodos más conectados
MATCH (n)-[r]-() RETURN n.id, labels(n), count(r) AS conns ORDER BY conns DESC LIMIT 20
```
