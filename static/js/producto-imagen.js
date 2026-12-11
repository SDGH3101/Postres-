/* Vista previa de la imagen seleccionada en alta/edición de productos. */
(function () {
  const input = document.querySelector("[data-imagen-input]");
  if (!input) return;

  const preview = document.querySelector("[data-imagen-preview]");
  if (!preview) return;

  const placeholder = preview.dataset.placeholder || "📷";
  const urlAnterior = preview.dataset.url || "";

  function mostrarPlaceholder() {
    preview.classList.remove("has-image");
    preview.classList.add("is-placeholder");
    preview.innerHTML = `<span aria-hidden="true">${placeholder}</span>`;
  }

  input.addEventListener("change", function () {
    const archivo = input.files && input.files[0];
    if (!archivo) {
      mostrarPlaceholder();
      return;
    }
    if (!archivo.type.startsWith("image/")) {
      mostrarPlaceholder();
      return;
    }
    const lector = new FileReader();
    lector.onload = function (evento) {
      preview.classList.add("has-image");
      preview.classList.remove("is-placeholder");
      preview.innerHTML = `<img src="${evento.target.result}" alt="Vista previa de ${archivo.name}">`;
    };
    lector.readAsDataURL(archivo);
  });

  // Si el usuario marca "limpiar" en el control de archivo, vuelve al estado anterior.
  input.form.addEventListener("reset", function () {
    if (urlAnterior) {
      preview.classList.add("has-image");
      preview.classList.remove("is-placeholder");
      preview.innerHTML = `<img src="${urlAnterior}" alt="Imagen actual del producto">`;
    } else {
      mostrarPlaceholder();
    }
  });
})();
