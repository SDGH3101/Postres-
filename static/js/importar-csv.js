/* Carga CSV: zona de arrastre, vista previa local y feedback al importar. */
(function () {
  const input = document.querySelector("[data-csv-input]");
  if (!input) return;

  const dropzone = document.querySelector("[data-dropzone]");
  const nombre = document.querySelector("[data-archivo-nombre]");
  const preview = document.querySelector("[data-import-preview]");
  const head = document.querySelector("[data-preview-head]");
  const body = document.querySelector("[data-preview-body]");
  const aviso = document.querySelector("[data-preview-aviso]");
  const form = document.querySelector("[data-import-form]");
  const submit = document.querySelector("[data-import-submit]");
  const requeridas = ["descripcion", "precio", "stock"];
  const alias = {
    producto: "descripcion", nombre: "descripcion", nombre_producto: "descripcion",
    precio_venta: "precio", valor: "precio",
    cantidad: "stock", existencias: "stock",
    minimo: "stock_minimo",
    caducidad: "fecha_caducidad", vencimiento: "fecha_caducidad",
    porcion: "porciones"
  };

  function normalizarColumna(nombre) {
    return String(nombre).trim().toLowerCase()
      .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
      .replace(/[\s-]+/g, "_");
  }

  function separador(texto) {
    const primera = texto.split(/\r?\n/, 1)[0] || "";
    const candidatos = [",", ";", "\t"];
    return candidatos.reduce((mejor, actual) =>
      primera.split(actual).length > primera.split(mejor).length ? actual : mejor
    );
  }

  function parsear(texto) {
    const delim = separador(texto);
    const filas = [];
    let fila = [];
    let celda = "";
    let entreComillas = false;
    for (let i = 0; i < texto.length; i++) {
      const caracter = texto[i];
      if (caracter === '"') {
        if (entreComillas && texto[i + 1] === '"') {
          celda += '"';
          i++;
        } else {
          entreComillas = !entreComillas;
        }
      } else if (caracter === delim && !entreComillas) {
        fila.push(celda.trim());
        celda = "";
      } else if ((caracter === "\n" || caracter === "\r") && !entreComillas) {
        if (caracter === "\r" && texto[i + 1] === "\n") i++;
        fila.push(celda.trim());
        if (fila.some(Boolean)) filas.push(fila);
        fila = [];
        celda = "";
      } else {
        celda += caracter;
      }
    }
    if (celda || fila.length) {
      fila.push(celda.trim());
      if (fila.some(Boolean)) filas.push(fila);
    }
    return filas;
  }

  function escapar(valor) {
    return String(valor).replace(/[&<>"']/g, (caracter) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    })[caracter]);
  }

  function mostrarPreview(texto) {
    const filas = parsear(texto);
    if (!filas.length) return;
    const crudas = filas[0].map((c) => c.trim());
    const columnas = crudas.map((c) => {
      const normalizada = normalizarColumna(c);
      return alias[normalizada] || normalizada;
    });
    head.innerHTML = crudas.map((c) => `<th>${escapar(c)}</th>`).join("");
    body.innerHTML = filas.slice(1, 6).map((fila) =>
      "<tr>" + crudas.map((_, i) => `<td>${escapar(fila[i] || "—")}</td>`).join("") + "</tr>"
    ).join("");
    const faltan = requeridas.filter((c) => !columnas.includes(c));
    aviso.textContent = faltan.length
      ? `Faltan columnas obligatorias: ${faltan.join(", ")}.`
      : `Columnas obligatorias detectadas. Mostrando ${Math.min(filas.length - 1, 5)} de ${filas.length - 1} filas.`;
    preview.hidden = false;
  }

  function mostrarArchivo(archivo) {
    if (!archivo) return;
    nombre.textContent = `${archivo.name} · ${(archivo.size / 1024).toFixed(1)} KB`;
    const lector = new FileReader();
    lector.onload = (evento) => mostrarPreview(String(evento.target.result || ""));
    lector.readAsText(archivo, "UTF-8");
  }

  input.addEventListener("change", () => mostrarArchivo(input.files[0]));

  if (dropzone) {
    ["dragenter", "dragover"].forEach((evento) =>
      dropzone.addEventListener(evento, (e) => {
        e.preventDefault();
        dropzone.classList.add("dragover");
      })
    );
    ["dragleave", "drop"].forEach((evento) =>
      dropzone.addEventListener(evento, (e) => {
        e.preventDefault();
        dropzone.classList.remove("dragover");
      })
    );
    dropzone.addEventListener("drop", (e) => {
      if (e.dataTransfer.files.length) {
        input.files = e.dataTransfer.files;
        mostrarArchivo(input.files[0]);
      }
    });
  }

  if (form && submit) {
    form.addEventListener("submit", () => {
      submit.classList.add("is-loading");
      submit.disabled = true;
      submit.innerHTML = '<span class="spinner"></span>Importando…';
    });
  }
})();
