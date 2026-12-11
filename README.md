# Postres Mariangel — Django + Django REST Framework

Migración del proyecto Java Spring Boot `postresjava` a **Python 3.12 + Django 5.1 + Django REST Framework**,
ampliado con **catálogo con imágenes**, **cálculo nutricional y de costos**, **comprobantes PDF** y **notificaciones HTTP reales con bitácora de integraciones**.

> **Importante:** este proyecto **no incluye integración de clima ni funciones meteorológicas**.

## 1. Requisitos

- Python 3.12+
- (Opcional) MySQL 8 si se quiere paridad con la base original.

## 2. Instalación

```powershell
cd C:\Users\samuel\Desktop\postresdjango
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_datos
.\.venv\Scripts\python.exe manage.py runserver
```

Abrir <http://127.0.0.1:8000/>. Las imágenes subidas se sirven desde `/media/` en desarrollo.

## 3. Usuarios de demostración

| Rol          | Correo                | Contraseña   |
|--------------|-----------------------|--------------|
| Emprendedor  | `laura@postres.com`   | `password`   |
| Empleado     | `david@postres.com`   | `password`   |
| Empleado     | `carla@postres.com`   | `password`   |
| Cliente      | `maria@email.com`     | `password`   |
| Cliente      | `andres@email.com`    | `password`   |
| Superusuario | `admin@postres.com`   | `Admin12345` |

> El formulario de login usa el campo `username` (nombre interno de `AuthenticationForm`), pero se diligencia con el correo.

## 4. Estructura

```
postresdjango/
├── apps/
│   ├── core/            # Dashboard, salud, errores, permisos, middleware, paginación, seed
│   ├── usuarios/        # Usuario (login por correo), Emprendedor, Empleado, Cliente, auth y roles
│   ├── catalogo/        # Categoría, Producto, Ingrediente, RecetaIngrediente, ImagenProducto,
│   │                    #   inventario, importación CSV, servicios de costos/nutrición y validadores
│   ├── ventas/          # Venta (pedido), DetalleVenta, Ingreso, señales de stock y comprobante PDF
│   ├── finanzas/        # Gasto, ComprasMenores, Presupuesto
│   ├── integraciones/   # Notificaciones HTTP reales y bitácora
│   └── reportes/        # KPIs, filtros multicriterio, estadísticas y exportaciones
├── config/              # settings, urls, wsgi/asgi
├── datos/               # CSV de carga inicial
├── media/               # Imágenes subidas (creada al subir el primer archivo)
├── static/              # CSS compartido
├── templates/           # Vistas HTML
├── manage.py
└── requirements.txt
```

### Módulos nuevos del catálogo

| Archivo | Responsabilidad |
|---|---|
| `validators.py` | Valida formato (JPG/PNG/WEBP) y tamaño máximo de imágenes. |
| `services.py` | Costos, porciones, nutrición, recálculo y reemplazo atómico de receta. |
| `signals.py` | Recalcula costos al cambiar la receta o el precio de un ingrediente. |
| `nutrition.py` | Adaptador **opcional** a Open Food Facts para completar datos nutricionales. |
| `test_recetas.py` | Pruebas de imágenes, costos, nutrición y endpoints. |

## 5. Funcionalidad principal

### Modelos y reglas de negocio
- Usuario personalizado con login por correo y perfiles 1:1 (`Emprendedor`, `Empleado`, `Cliente`).
- `Producto` con categoría, tipo, precio, stock, stock mínimo y caducidad; propiedades `estado_inventario`,
  `disponible_para_venta`, `dias_para_caducar`, `imagen_principal`, `sin_imagen` y `margen_por_porcion`.
- **Receta:** `Ingrediente` (precio unitario + tabla nutricional local por cada 100 g/ml/u),
  `RecetaIngrediente` (cantidad por producto, unicidad por ingrediente) y `porciones` en `Producto`.
- **Imágenes:** `ImagenProducto` admite **archivo local o URL externa** (exactamente una), con formato
  JPG/PNG/WEBP, máximo 5 MB por defecto (`MAX_IMAGEN_BYTES`) y una sola imagen principal por producto.
  Si el postre no tiene imagen, la API devuelve `imagen_url: null` y `tiene_imagen: false`.
- `Venta` multi-producto (pedido) con estado (`pendiente`, `pagado`, `entregado`, `cancelado`) y medio de pago.
- Señales Django que replican los *triggers* de MySQL: descuento de stock, generación automática de `Ingreso`,
  restauración de stock y anulación de ingresos al eliminar/cancelar una venta.
- Restricciones `CheckConstraint` para precios/stock/cantidades no negativos y llaves foráneas.

### Costos y nutrición
- `calcular_costo_receta()` suma el precio proporcional de cada insumo (cantidad convertida a unidad base).
- `costo_por_porcion = costo_receta / porciones`, cacheado en `Producto` y recalculado automáticamente por señales.
- `calcular_nutricion()` devuelve totales y valores por porción de calorías, azúcares, grasas,
  carbohidratos y proteínas usando la tabla local del ingrediente (sin depender de internet).
- Actualizar precios de ingredientes recalcula todos los postres afectados:
  - API: `PATCH /api/v1/ingredientes/{id}/actualizar-precio/`
  - Admin: acción de recálculo y edición inline de la receta.
  - Comando: `manage.py recalcular_costos [--producto ID]`.
- Opcionalmente se puede completar nutrición desde Open Food Facts (`completar-nutricion`), sin impacto si no hay red.

### Validaciones y seguridad
- Validaciones de dominio en servicios (`registrar_venta`, `cambiar_estado`) y en formularios/serializers.
- Manejo centralizado de excepciones (`apps/core/exceptions.py`) con respuestas JSON consistentes.
- Permisos por rol (emprendedor,empleado,cliente) en web y API; solo el emprendedor modifica catálogo.
- CSRF en formularios, cookies `HttpOnly`/`SameSite`, cabeceras `X-Frame-Options`, `nosniff`, HSTS en producción.
- ORM de Django (consultas parametrizadas) para prevenir inyección SQL.
- Throttling de DRF y autenticación por sesión o token.

### API REST (`/api/v1/`)
- Token: `POST /api/v1/auth/token/` con `username` (correo) y `password`.
- ViewSets: `categorias`, `productos`, `ingredientes`, `imagenes`, `ventas`, `gastos`,
  `compras-menores`, `presupuestos`, `usuarios`, `empleados`, `clientes`, `emprendedores`,
  `integraciones/logs` e `integraciones/notificaciones`.
- Acciones nuevas del catálogo:
  - `GET /api/v1/productos/{id}/costos/`
  - `GET /api/v1/productos/{id}/nutricion/`
  - `GET|PUT /api/v1/productos/{id}/receta/` (PUT reemplaza la receta de forma atómica)
  - `POST /api/v1/productos/{id}/imagenes/` (archivo multipart o `url_externa`)
  - `PATCH /api/v1/ingredientes/{id}/actualizar-precio/`
  - `POST /api/v1/ingredientes/{id}/completar-nutricion/`
- Pedidos y comprobantes:
  - `GET /api/v1/ventas/{id}/comprobante/` → PDF del pedido.
  - Web: `/ventas/{id}/comprobante/`.
- Reportes: `reportes/kpis`, `reportes/estadisticas`, `reportes/periodos`,
  `reportes/productos-mas-vendidos`, `reportes/ventas-por-categoria`, `reportes/ventas-por-empleado`,
  `reportes/gastos-por-categoria`, `reportes/balance`, `reportes/flujo-caja`,
  `reportes/productos-sin-rotacion`, `reportes/ventas`, `reportes/exportar/csv`, `reportes/exportar/excel`.
- Integraciones: `POST /api/v1/integraciones/notificar/`, `GET|POST /api/v1/integraciones/notificaciones/`,
  `GET /api/v1/integraciones/logs/` y la vista web `/integraciones/`.

### Carga masiva de datos
```powershell
# Datos demo completos (categorías, productos, usuarios, ventas, gastos, presupuestos)
.\.venv\Scripts\python.exe manage.py seed_datos
.\.venv\Scripts\python.exe manage.py seed_datos --limpiar   # borra movimientos y recarga

# Catálogo desde CSV (también disponible desde la interfaz web)
.\.venv\Scripts\python.exe manage.py cargar_catalogo_csv datos/productos_iniciales.csv

# Recalcular costos de recetas
.\.venv\Scripts\python.exe manage.py recalcular_costos
.\.venv\Scripts\python.exe manage.py recalcular_costos --producto 1
```

### Pedidos, comprobantes y notificaciones
- El pedido es la entidad `Venta` existente: selección de postres, cantidades y total calculado por el servicio.
- El campo `medio_pago` se conserva como dato del pedido y aparece en comprobantes y reportes;
  **no existe pasarela de pago integrada**.
- Notificaciones salientes: `POST /api/v1/integraciones/notificar/` con `destinatario`, `mensaje`
  y `canal` (`whatsapp|email|sms`).
  - Modo `real` (por defecto): exige `NOTIFICACIONES_WEBHOOK_URL` HTTP/HTTPS; envía JSON con
    `requests`, `Content-Type: application/json`, timeout (`HTTP_TIMEOUT`), token Bearer y firma HMAC
    SHA-256 opcionales; registra éxito o fallo en `IntegracionLog` y `Notificacion`.
  - Modo `simulado`: solo si se configura explícitamente `NOTIFICACIONES_MODO=simulado`; no hace HTTP.
  - Sin URL o con URL inválida en modo `real`: fallo controlado con HTTP 502 en la API y en la vista web,
    notificación `fallida` y log de error; nunca se reporta éxito falso.
- Comprobante PDF con detalle, cantidades, precios, total, cliente, empleado, medio de pago y estado.
  Se genera con ReportLab en `apps/ventas/pdf.py` y se descarga desde la ficha de la venta.

### Reportes y estadísticas
- Filtros combinables: rango de fechas, categoría, producto, empleado, cliente, medio de pago, estado y búsqueda.
- KPIs: ingresos, gastos, utilidad, margen, ticket promedio y número de ventas.
- Ranking de productos más vendidos, postre más popular, ventas por categoría/empleado/estado/medio de pago,
  gastos por categoría, productos sin rotación y flujo de caja.
- Exportación a CSV (UTF-8 con BOM, separador `;`) y Excel (`.xlsx` con `openpyxl`).
- Vista imprimible: `/reportes/imprimir/`.

## 6. Pruebas

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test --verbosity=2
```

**127 pruebas automatizadas, todas aprobadas.** Cubren autenticación y roles, CRUD de catálogo,
inventario, imágenes (formatos y fuentes), recetas/costos/nutrición, actualización de precios,
registro de ventas, señales de stock/ingresos, cancelación y eliminación, comprobantes PDF,
finanzas, reportes/KPIs, exportaciones e integraciones (envío HTTP real simulado con mocks, firma,
modo explícito, timeout, HTTP 5xx, URL inválida, respuesta 502 y permisos).

## 7. Base de datos MySQL opcional

En `.env`:

```
DB_ENGINE=mysql
DB_NAME=postres
DB_USER=root
DB_PASSWORD=tu_clave
DB_HOST=127.0.0.1
DB_PORT=3306
```

Luego `manage.py migrate`. Sin `DB_ENGINE=mysql` se usa SQLite (`db.sqlite3`), ideal para desarrollo y pruebas.

## 8. Producción (resumen)

1. `DJANGO_DEBUG=False`, `DJANGO_SECRET_KEY` robusta y `DJANGO_ALLOWED_HOSTS` con el dominio real.
2. `manage.py collectstatic` y servir `staticfiles/` con Nginx/WhiteNoise.
3. Servir `/media/` con Nginx o un almacenamiento de objetos (S3/MinIO).
4. Servidor WSGI/ASGI (Gunicorn/uWSGI) detrás de Nginx con HTTPS.
5. Base de datos MySQL/PostgreSQL con usuario dedicado y respaldos programados.
6. Revisar `manage.py check --deploy`.

## 9. Notas de la migración

- El proyecto Java original (`postresjava`) **no fue modificado**.
- Los *triggers* de MySQL se sustituyeron por señales de Django equivalentes.
- Se añadió un verificador de hashes bcrypt `$2a$`/`$2b$` para compatibilidad con contraseñas de Spring.
- Se incorporaron campos de checklist que el esquema original no tenía: `Producto.categoria`, `Venta.estado`,
  `Venta.cliente` opcional y `Venta.stock_restaurado`.
- La integración meteorológica presente en una versión anterior fue **retirada por completo**.
- La pasarela de pago (simulada y Stripe test) fue **retirada por completo**; se conserva
  `Venta.MEDIOS_PAGO` como dato de negocio para comprobantes y reportes.
