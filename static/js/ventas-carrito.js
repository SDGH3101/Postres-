/* Carrito dinámico: N productos, recálculo de subtotales y total en tiempo real. */
(function () {
  const datos = document.getElementById("productos-data");
  const cuerpo = document.querySelector("[data-carrito-body]");
  const plantilla = document.getElementById("fila-producto");
  const agregar = document.querySelector("[data-agregar]");
  if (!datos || !cuerpo || !plantilla || !agregar) return;

  const productos = JSON.parse(datos.textContent || "[]");
  const totalForms = document.querySelector('[name="items-TOTAL_FORMS"]');
  const initialForms = document.querySelector('[name="items-INITIAL_FORMS"]');
  const inicial = initialForms ? parseInt(initialForms.value, 10) || 0 : 0;
  const totalEl = document.querySelector("[data-total]");
  const resumenEl = document.querySelector("[data-resumen]");
  const vacioEl = document.querySelector("[data-carrito-vacio]");
  const moneda = new Intl.NumberFormat("es-CO", {
    style: "currency", currency: "COP", maximumFractionDigits: 0,
  });

  function formato(valor) {
    return moneda.format(valor || 0);
  }

  function llenarOpciones(select) {
    const anterior = select.value;
    select.replaceChildren(new Option("Selecciona un producto", ""));
    productos.forEach((p) => {
      const opcion = new Option(`${p.nombre} — ${formato(Number(p.precio))}`, String(p.id));
      opcion.dataset.precio = String(p.precio);
      opcion.dataset.imagen = p.imagen || "";
      select.add(opcion);
    });
    select.value = anterior;
  }

  function pintarThumb(thumb, imagen) {
    thumb.replaceChildren();
    if (imagen) {
      thumb.classList.remove("is-placeholder");
      thumb.classList.add("has-image");
      const img = document.createElement("img");
      img.src = imagen;
      img.alt = "";
      thumb.appendChild(img);
    } else {
      thumb.classList.add("is-placeholder");
      thumb.classList.remove("has-image");
      const emoji = document.createElement("span");
      emoji.setAttribute("aria-hidden", "true");
      emoji.textContent = "🍰";
      thumb.appendChild(emoji);
    }
  }

  function actualizarFila(fila) {
    const select = fila.querySelector("[data-producto]");
    const opcion = select && select.options[select.selectedIndex];
    const precio = opcion && opcion.dataset.precio ? Number(opcion.dataset.precio) : 0;
    const cantidadInput = fila.querySelector("[data-cantidad]");
    const cantidad = Math.max(0, parseInt(cantidadInput && cantidadInput.value, 10) || 0);
    const subtotal = precio * cantidad;

    fila.querySelector("[data-precio]").textContent = precio ? formato(precio) : "—";
    fila.querySelector("[data-subtotal]").textContent = formato(subtotal);
    pintarThumb(fila.querySelector("[data-thumb]"), opcion && opcion.dataset.imagen);
    return { subtotal, unidades: cantidad, conProducto: Boolean(precio) };
  }

  function renumerar() {
    const filas = Array.from(cuerpo.querySelectorAll(".cart-row"));
    filas.forEach((fila, indice) => {
      fila.querySelectorAll("[name]").forEach((campo) => {
        campo.name = campo.name.replace(/^items-\d+-/, `items-${indice}-`);
      });
    });
    if (totalForms) totalForms.value = String(filas.length);
    if (initialForms) initialForms.value = String(Math.min(inicial, filas.length));
    return filas;
  }

  function actualizarTodo() {
    const filas = Array.from(cuerpo.querySelectorAll(".cart-row"));
    let total = 0, unidades = 0, productosDistintos = 0;
    filas.forEach((fila) => {
      const datosFila = actualizarFila(fila);
      total += datosFila.subtotal;
      unidades += datosFila.unidades;
      if (datosFila.conProducto) productosDistintos += 1;
    });
    totalEl.textContent = formato(total);
    resumenEl.textContent = `${productosDistintos} producto(s) · ${unidades} unidad(es)`;
    if (vacioEl) vacioEl.hidden = filas.length > 0;
  }

  cuerpo.querySelectorAll("[data-producto]").forEach(llenarOpciones);

  cuerpo.addEventListener("change", (evento) => {
    if (evento.target.matches("[data-producto], [data-cantidad]")) actualizarTodo();
  });
  cuerpo.addEventListener("input", (evento) => {
    if (evento.target.matches("[data-cantidad]")) actualizarTodo();
  });

  cuerpo.addEventListener("click", (evento) => {
    const boton = evento.target.closest("[data-quitar]");
    if (!boton) return;
    const fila = boton.closest(".cart-row");
    const filas = cuerpo.querySelectorAll(".cart-row");
    if (filas.length > 1) {
      fila.remove();
    } else {
      const select = fila.querySelector("[data-producto]");
      select.value = "";
      fila.querySelector("[data-cantidad]").value = 1;
    }
    renumerar();
    actualizarTodo();
  });

  agregar.addEventListener("click", () => {
    const fila = plantilla.content.firstElementChild.cloneNode(true);
    llenarOpciones(fila.querySelector("[data-producto]"));
    cuerpo.appendChild(fila);
    renumerar();
    actualizarTodo();
    fila.querySelector("[data-producto]").focus();
  });

  renumerar();
  actualizarTodo();
})();
