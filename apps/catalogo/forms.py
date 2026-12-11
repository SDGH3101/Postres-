"""Formularios y carga masiva del catálogo."""
import csv
import io
import unicodedata
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.catalogo.models import (
    Categoria,
    ImagenProducto,
    Ingrediente,
    Producto,
    RecetaIngrediente,
)
from apps.catalogo.validators import validar_formato_imagen


class ProductoForm(forms.ModelForm):
    """Alta/edición de productos con imagen principal opcional."""

    imagen = forms.ImageField(
        label="Imagen del producto",
        required=False,
        validators=[validar_formato_imagen],
        help_text="JPG, PNG o WEBP · máximo 5 MB. Se mostrará como imagen principal.",
        widget=forms.ClearableFileInput(
            attrs={"accept": "image/jpeg,image/png,image/webp", "data-imagen-input": "true"}
        ),
    )

    class Meta:
        model = Producto
        fields = ["descripcion", "tipo", "categoria", "precio", "stock", "stock_minimo", "fecha_caducidad"]
        widgets = {
            "descripcion": forms.TextInput(attrs={"placeholder": "Ej. Torta de chocolate"}),
            "fecha_caducidad": forms.DateInput(attrs={"type": "date"}),
            "precio": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "stock": forms.NumberInput(attrs={"min": "0"}),
            "stock_minimo": forms.NumberInput(attrs={"min": "0"}),
        }

    def clean_descripcion(self):
        descripcion = (self.cleaned_data.get("descripcion") or "").strip()
        if len(descripcion) < 3:
            raise ValidationError("La descripción debe tener al menos 3 caracteres.")
        return descripcion

    def save(self, commit=True):
        producto = super().save(commit=commit)
        imagen = self.cleaned_data.get("imagen")
        if imagen and commit:
            self._guardar_imagen_principal(producto, imagen)
        return producto

    @staticmethod
    def _guardar_imagen_principal(producto: Producto, imagen):
        """Crea o reemplaza la imagen principal sin acumular archivos huérfanos."""
        actual = producto.imagenes.filter(es_principal=True).first() or producto.imagenes.first()
        if actual:
            if actual.archivo and actual.archivo.name != imagen.name:
                actual.archivo.delete(save=False)
            actual.archivo = imagen
            actual.url_externa = None
            actual.alt_text = f"Imagen de {producto.descripcion}"
            actual.es_principal = True
            actual.save()
        else:
            ImagenProducto.objects.create(
                producto=producto,
                archivo=imagen,
                alt_text=f"Imagen de {producto.descripcion}",
                es_principal=True,
            )


class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ["nombre_categoria"]
        widgets = {"nombre_categoria": forms.TextInput(attrs={"placeholder": "Ej. Chocolates"})}


class IngredienteForm(forms.ModelForm):
    """Materia prima: unidad, precio, existencias y alerta de stock bajo."""

    class Meta:
        model = Ingrediente
        fields = [
            "nombre",
            "descripcion",
            "unidad",
            "precio_unitario",
            "stock_actual",
            "stock_minimo",
            "activo",
            "calorias",
            "azucares",
            "grasas",
            "carbohidratos",
            "proteinas",
        ]
        widgets = {
            "nombre": forms.TextInput(attrs={"placeholder": "Ej. Harina de trigo"}),
            "descripcion": forms.TextInput(attrs={"placeholder": "Marca, presentación o especificaciones"}),
            "precio_unitario": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "stock_actual": forms.NumberInput(attrs={"step": "0.001", "min": "0"}),
            "stock_minimo": forms.NumberInput(attrs={"step": "0.001", "min": "0"}),
            "calorias": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "azucares": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "grasas": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "carbohidratos": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "proteinas": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
        }

    def clean_nombre(self):
        nombre = (self.cleaned_data.get("nombre") or "").strip()
        if len(nombre) < 2:
            raise ValidationError("El nombre debe tener al menos 2 caracteres.")
        existentes = Ingrediente.objects.filter(nombre__iexact=nombre)
        if self.instance and self.instance.pk:
            existentes = existentes.exclude(pk=self.instance.pk)
        if existentes.exists():
            raise ValidationError("Ya existe una materia prima con ese nombre.")
        return nombre

    def clean(self):
        datos = super().clean()
        if datos.get("precio_unitario") is not None and datos["precio_unitario"] < 0:
            self.add_error("precio_unitario", "El precio no puede ser negativo.")
        if datos.get("stock_actual") is not None and datos["stock_actual"] < 0:
            self.add_error("stock_actual", "El stock actual no puede ser negativo.")
        if datos.get("stock_minimo") is not None and datos["stock_minimo"] < 0:
            self.add_error("stock_minimo", "El stock mínimo no puede ser negativo.")
        return datos


class RecetaIngredienteForm(forms.ModelForm):
    class Meta:
        model = RecetaIngrediente
        fields = ["ingrediente", "cantidad"]
        widgets = {"cantidad": forms.NumberInput(attrs={"step": "0.001", "min": "0"})}

    def clean_cantidad(self):
        cantidad = self.cleaned_data.get("cantidad")
        if cantidad is None or cantidad <= 0:
            raise ValidationError("La cantidad debe ser mayor que cero.")
        return cantidad


class RecetaProductoForm(forms.ModelForm):
    """Datos del producto que afectan el costo por porción de la receta."""

    class Meta:
        model = Producto
        fields = ["porciones"]
        widgets = {"porciones": forms.NumberInput(attrs={"min": "1", "step": "1"})}

    def clean_porciones(self):
        porciones = self.cleaned_data.get("porciones")
        if porciones is None or porciones < 1:
            raise ValidationError("La receta debe rendir al menos una porción.")
        return porciones


class ImportarProductosForm(forms.Form):
    archivo = forms.FileField(
        label="Archivo CSV",
        help_text=(
            "Hasta 5 MB. Columnas obligatorias: descripcion, precio, stock. "
            "Opcionales: tipo, categoria, stock_minimo, fecha_caducidad, porciones."
        ),
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv", "data-csv-input": "true"}),
    )

    def clean_archivo(self):
        archivo = self.cleaned_data["archivo"]
        if not archivo.name.lower().endswith(".csv"):
            raise ValidationError("El archivo debe tener extensión .csv")
        if archivo.size > 5 * 1024 * 1024:
            raise ValidationError("El archivo no puede superar 5 MB.")
        archivo.seek(0)
        return archivo


COLUMNAS_OBLIGATORIAS = ("descripcion", "precio", "stock")

# Encabezados tolerantes: acentos, mayúsculas, espacios y sinónimos frecuentes.
ALIAS_COLUMNAS = {
    "descripcion": "descripcion",
    "producto": "descripcion",
    "nombre": "descripcion",
    "nombre_producto": "descripcion",
    "precio": "precio",
    "precio_venta": "precio",
    "valor": "precio",
    "stock": "stock",
    "cantidad": "stock",
    "existencias": "stock",
    "stock_minimo": "stock_minimo",
    "minimo": "stock_minimo",
    "tipo": "tipo",
    "categoria": "categoria",
    "fecha_caducidad": "fecha_caducidad",
    "caducidad": "fecha_caducidad",
    "vencimiento": "fecha_caducidad",
    "porciones": "porciones",
    "porcion": "porciones",
}


def _normalizar_columna(nombre: str) -> str:
    texto = unicodedata.normalize("NFKD", (nombre or "").strip().lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.replace(" ", "_").replace("-", "_")
    return ALIAS_COLUMNAS.get(texto, texto)


def _detectar_delimitador(contenido: str) -> str:
    primera = next((linea for linea in contenido.splitlines() if linea.strip()), "")
    candidatos = {",": primera.count(","), ";": primera.count(";"), "\t": primera.count("\t")}
    delimitador = max(candidatos, key=candidatos.get)
    return delimitador if candidatos[delimitador] else ","


def _decodificar(contenido) -> str:
    if isinstance(contenido, str):
        return contenido
    for codificacion in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return contenido.decode(codificacion)
        except UnicodeDecodeError:
            continue
    raise ValueError("No se pudo leer el archivo. Guarda el CSV en UTF-8.")


def _parse_decimal(valor, campo: str) -> Decimal:
    texto = (valor or "").strip().replace("$", "").replace(" ", "")
    if not texto:
        return Decimal("0")
    # Acepta 1.234,56 o 1234.56 sin confundir el separador de miles.
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        return Decimal(texto)
    except InvalidOperation as exc:
        raise ValueError(f"{campo} inválido: «{valor}».") from exc


def _parse_entero(valor, campo: str, defecto: int = 0) -> int:
    texto = (valor or "").strip()
    if not texto:
        return defecto
    try:
        return int(Decimal(texto.replace(",", ".")))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{campo} debe ser un número entero.") from exc


def _parse_fecha(valor: str):
    valor = (valor or "").strip()
    if not valor:
        return None
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(valor, formato).date()
        except ValueError:
            continue
    raise ValueError("fecha_caducidad inválida (usa AAAA-MM-DD o DD/MM/AAAA).")


def importar_productos_csv(archivo) -> dict:
    """Carga masiva de productos desde CSV. Cada fila se valida y guarda en su propio savepoint."""
    contenido = archivo.read() if hasattr(archivo, "read") else archivo
    contenido = _decodificar(contenido)
    if not contenido.strip():
        raise ValidationError("El archivo CSV está vacío.")

    delimitador = _detectar_delimitador(contenido)
    lector = csv.DictReader(io.StringIO(contenido), delimiter=delimitador)
    if not lector.fieldnames:
        raise ValidationError("El CSV no tiene encabezados.")
    columnas = [_normalizar_columna(c) for c in lector.fieldnames]
    faltantes = [c for c in COLUMNAS_OBLIGATORIAS if c not in columnas]
    if faltantes:
        raise ValidationError(
            "El CSV debe incluir las columnas obligatorias: "
            + ", ".join(COLUMNAS_OBLIGATORIAS)
            + f". Faltan: {', '.join(faltantes)}."
        )
    lector.fieldnames = columnas
    duplicadas = {c for c in columnas if columnas.count(c) > 1}
    if duplicadas:
        raise ValidationError(
            "El CSV tiene columnas repetidas: " + ", ".join(sorted(duplicadas)) + "."
        )

    resultado = {
        "creados": 0,
        "actualizados": 0,
        "errores": [],
        "total": 0,
        "filas": [],
        "columnas": columnas,
        "delimitador": "coma" if delimitador == "," else ("punto y coma" if delimitador == ";" else "tabulador"),
    }
    for numero, fila in enumerate(lector, start=2):
        fila = {(k or "").strip(): (v or "").strip() for k, v in fila.items()}
        if not any(fila.values()):
            continue
        resultado["total"] += 1
        descripcion = fila.get("descripcion", "")
        try:
            with transaction.atomic():
                if len(descripcion) < 3:
                    raise ValueError("La descripción debe tener al menos 3 caracteres.")
                if len(descripcion) > 200:
                    raise ValueError("La descripción no puede superar 200 caracteres.")

                precio = _parse_decimal(fila.get("precio"), "precio")
                if precio < 0:
                    raise ValueError("precio no puede ser negativo.")
                stock = _parse_entero(fila.get("stock"), "stock")
                stock_minimo = _parse_entero(fila.get("stock_minimo"), "stock_minimo", defecto=5)
                porciones = _parse_entero(fila.get("porciones"), "porciones", defecto=1)
                if stock < 0 or stock_minimo < 0:
                    raise ValueError("stock y stock_minimo no pueden ser negativos.")
                if porciones < 1:
                    raise ValueError("porciones debe ser al menos 1.")

                tipo = (fila.get("tipo") or Producto.TIPO_POSTRE).strip().lower()
                if tipo not in dict(Producto.TIPOS):
                    raise ValueError(f"tipo inválido: «{tipo}». Usa postre, bebida u otro.")

                nombre_categoria = (fila.get("categoria") or "").strip()
                categoria = None
                if nombre_categoria:
                    if len(nombre_categoria) > 80:
                        raise ValueError("La categoría no puede superar 80 caracteres.")
                    categoria, _ = Categoria.objects.get_or_create(nombre_categoria=nombre_categoria)

                producto = Producto.objects.filter(descripcion__iexact=descripcion).first()
                creado = producto is None
                producto = producto or Producto(descripcion=descripcion)
                producto.descripcion = descripcion
                producto.tipo = tipo
                producto.categoria = categoria
                producto.precio = precio
                producto.stock = stock
                producto.stock_minimo = stock_minimo
                producto.porciones = porciones
                producto.fecha_caducidad = _parse_fecha(fila.get("fecha_caducidad", ""))
                producto.full_clean()
                producto.save()
                estado = "creado" if creado else "actualizado"
                detalle = "Producto nuevo creado." if creado else "Producto existente actualizado."
                resultado["creados" if creado else "actualizados"] += 1
                resultado["filas"].append(
                    {
                        "fila": numero,
                        "descripcion": descripcion,
                        "estado": estado,
                        "detalle": detalle,
                        "monto": precio,
                        "stock": stock,
                    }
                )
        except ValidationError as exc:
            mensaje = "; ".join(exc.messages) if hasattr(exc, "messages") else str(exc)
            resultado["errores"].append({"fila": numero, "error": mensaje})
            resultado["filas"].append(
                {
                    "fila": numero,
                    "descripcion": descripcion or "—",
                    "estado": "error",
                    "detalle": mensaje,
                }
            )
        except (ValueError, InvalidOperation) as exc:
            resultado["errores"].append({"fila": numero, "error": str(exc)})
            resultado["filas"].append(
                {
                    "fila": numero,
                    "descripcion": descripcion or "—",
                    "estado": "error",
                    "detalle": str(exc),
                }
            )
        except Exception as exc:  # noqa: BLE001 - se informa la fila sin abortar el resto
            mensaje = f"Error inesperado al guardar la fila: {exc}"
            resultado["errores"].append({"fila": numero, "error": mensaje})
            resultado["filas"].append(
                {
                    "fila": numero,
                    "descripcion": descripcion or "—",
                    "estado": "error",
                    "detalle": mensaje,
                }
            )
    resultado["validas"] = resultado["creados"] + resultado["actualizados"]
    return resultado
