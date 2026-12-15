const seccionLogin = document.getElementById("seccion-login");
const seccionApp = document.getElementById("seccion-app");
const estadoUsuario = document.getElementById("estado-usuario");
const avisoRol = document.getElementById("aviso-rol");
const btnLogout = document.getElementById("btn-logout");

const formLogin = document.getElementById("form-login");
const mensajeLogin = document.getElementById("mensaje-login");

const formBin = document.getElementById("form-bin");
const mensajeBin = document.getElementById("mensaje-bin");
const tablaBins = document.getElementById("tabla-bins");
const selectBinCorrida = document.getElementById("corrida-bin");

const formCorrida = document.getElementById("form-corrida");
const mensajeCorrida = document.getElementById("mensaje-corrida");
const tablaCorridas = document.getElementById("tabla-corridas");
const resumenMetricas = document.getElementById("resumen-metricas");

const tabBtnAuditoria = document.getElementById("tab-btn-auditoria");
const tablaAlertasJefe = document.getElementById("tabla-alertas-jefe");
const tablaLogsJefe = document.getElementById("tabla-logs-jefe");

let rolActual = null;

function mostrarMensaje(elemento, texto, tipo) {
  elemento.textContent = texto;
  elemento.className = `mensaje ${tipo}`;
}

function limpiarMensaje(elemento) {
  elemento.textContent = "";
  elemento.className = "mensaje";
}

// Manejo de pestañas
document.querySelectorAll(".tab-btn").forEach((boton) => {
  boton.addEventListener("click", async () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("activo"));
    document.querySelectorAll(".tab-contenido").forEach((c) => c.classList.remove("activo"));

    boton.classList.add("activo");
    const targetId = boton.getAttribute("data-tab");
    document.getElementById(targetId).classList.add("activo");

    if (targetId === "tab-reportes") {
      await cargarResumen();
    }
    if (targetId === "tab-auditoria" && rolActual === "jefe_planta") {
      await cargarAuditoria();
    }
  });
});

async function cargarEstado() {
  const res = await fetch("/api/estado");
  const data = await res.json();

  if (data.usuario) {
    rolActual = data.rol;
    seccionLogin.classList.add("oculto");
    seccionApp.classList.remove("oculto");
    estadoUsuario.textContent = `${data.nombre} (${data.rol})`;
    avisoRol.textContent =
      data.rol === "jefe_planta"
        ? "Perfil Jefe de Planta: puedes registrar datos, cambiar el estado de bins y supervisar alertas (>8%)."
        : "Perfil Operario: puedes registrar recepción de bins, corridas de extrusión y revisar reportes.";
    btnLogout.classList.remove("oculto");

    if (data.rol === "jefe_planta") {
      tabBtnAuditoria.classList.remove("oculto");
    } else {
      tabBtnAuditoria.classList.add("oculto");
      document.getElementById("tab-auditoria").classList.remove("activo");
    }

    await cargarBins();
    await cargarCorridas();
    await cargarResumen();
  } else {
    rolActual = null;
    seccionLogin.classList.remove("oculto");
    seccionApp.classList.add("oculto");
    estadoUsuario.textContent = "Sin sesión iniciada";
    avisoRol.textContent = "";
    btnLogout.classList.add("oculto");
    tabBtnAuditoria.classList.add("oculto");
  }
}

formLogin.addEventListener("submit", async (e) => {
  e.preventDefault();
  limpiarMensaje(mensajeLogin);

  const usuario = document.getElementById("login-usuario").value.trim();
  const password = document.getElementById("login-password").value;

  const res = await fetch("/api/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ usuario, password }),
  });
  const data = await res.json();

  if (!res.ok || !data.ok) {
    mostrarMensaje(mensajeLogin, data.error || "No se pudo iniciar sesión.", "error");
    return;
  }

  formLogin.reset();
  await cargarEstado();
});

btnLogout.addEventListener("click", async () => {
  await fetch("/api/logout", { method: "POST" });
  await cargarEstado();
});

async function cambiarEstadoBin(binId, nuevoEstado) {
  const res = await fetch(`/api/bins/${binId}/estado`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ estado: nuevoEstado }),
  });
  const data = await res.json();
  if (!res.ok || !data.ok) {
    mostrarMensaje(mensajeBin, data.error || "No se pudo actualizar el estado.", "error");
    await cargarBins();
    return;
  }
  mostrarMensaje(mensajeBin, `Estado del bin actualizado a ${data.estado}.`, "ok");
  await cargarBins();
  await cargarResumen();
}

async function cargarBins() {
  const res = await fetch("/api/bins");
  const lista = await res.json();

  tablaBins.innerHTML = "";
  selectBinCorrida.innerHTML = `<option value="">Sin vincular a bin específico</option>`;

  if (!Array.isArray(lista) || lista.length === 0) {
    tablaBins.innerHTML = `<tr><td colspan="7">Aún no hay bins registrados.</td></tr>`;
    return;
  }

  lista.forEach((b) => {
    if (b.estado === "DISPONIBLE") {
      const opt = document.createElement("option");
      opt.value = b.id;
      opt.textContent = `${b.codigo_bin} · ${b.tipo_material} (${b.peso_neto} kg)`;
      selectBinCorrida.appendChild(opt);
    }

    let celdaEstado = b.estado;
    if (rolActual === "jefe_planta") {
      celdaEstado = `
        <select class="select-estado-bin" data-bin-id="${b.id}">
          <option value="DISPONIBLE" ${b.estado === "DISPONIBLE" ? "selected" : ""}>DISPONIBLE</option>
          <option value="CONSUMIDO" ${b.estado === "CONSUMIDO" ? "selected" : ""}>CONSUMIDO</option>
          <option value="RECHAZADO" ${b.estado === "RECHAZADO" ? "selected" : ""}>RECHAZADO</option>
        </select>
      `;
    }

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>${b.codigo_bin}</strong></td>
      <td>${b.proveedor}</td>
      <td>${b.tipo_material}</td>
      <td>${b.peso_bruto}</td>
      <td>${b.tara}</td>
      <td><strong>${b.peso_neto}</strong></td>
      <td>${celdaEstado}</td>
    `;
    tablaBins.appendChild(tr);
  });

  document.querySelectorAll(".select-estado-bin").forEach((sel) => {
    sel.addEventListener("change", async (ev) => {
      await cambiarEstadoBin(ev.target.getAttribute("data-bin-id"), ev.target.value);
    });
  });
}

formBin.addEventListener("submit", async (e) => {
  e.preventDefault();
  limpiarMensaje(mensajeBin);

  const payload = {
    proveedor: document.getElementById("bin-proveedor").value.trim(),
    tipo_material: document.getElementById("bin-material").value,
    peso_bruto: document.getElementById("bin-bruto").value,
    tara: document.getElementById("bin-tara").value,
  };

  const res = await fetch("/api/bins", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();

  if (!res.ok || !data.ok) {
    mostrarMensaje(mensajeBin, data.error || "Error al guardar el bin.", "error");
    return;
  }

  mostrarMensaje(
    mensajeBin,
    `Bin ${data.codigo_bin} registrado con peso neto de ${data.peso_neto} kg.`,
    "ok"
  );
  formBin.reset();
  document.getElementById("bin-tara").value = "30";
  await cargarBins();
  await cargarResumen();
});

async function cargarCorridas() {
  const res = await fetch("/api/corridas");
  const lista = await res.json();

  tablaCorridas.innerHTML = "";
  if (!Array.isArray(lista) || lista.length === 0) {
    tablaCorridas.innerHTML = `<tr><td colspan="7">Aún no hay corridas registradas.</td></tr>`;
    return;
  }

  lista.forEach((c) => {
    const badge = c.alerta_merma
      ? `<span class="badge-alerta">Alerta (>8%)</span>`
      : `<span class="badge-ok">Dentro de rango</span>`;

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>${c.codigo_corrida}</strong></td>
      <td>${c.codigo_bin || "-"}</td>
      <td>${c.kilos_entrada}</td>
      <td>${c.kilos_pellet}</td>
      <td><strong>${c.porcentaje_merma}%</strong></td>
      <td>${badge}</td>
      <td>${c.causal_tecnica || "-"}</td>
    `;
    tablaCorridas.appendChild(tr);
  });
}

formCorrida.addEventListener("submit", async (e) => {
  e.preventDefault();
  limpiarMensaje(mensajeCorrida);

  const payload = {
    bin_id: selectBinCorrida.value || null,
    kilos_entrada: document.getElementById("corrida-entrada").value,
    kilos_pellet: document.getElementById("corrida-pellet").value,
    causal_tecnica: document.getElementById("corrida-causal").value.trim(),
  };

  const res = await fetch("/api/corridas", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();

  if (!res.ok || !data.ok) {
    mostrarMensaje(mensajeCorrida, data.error || "Error al registrar la corrida.", "error");
    return;
  }

  const tipoMsg = data.alerta_merma ? "error" : "ok";
  mostrarMensaje(
    mensajeCorrida,
    `Corrida ${data.codigo_corrida} guardada. Merma calculada: ${data.porcentaje_merma}%.`,
    tipoMsg
  );
  formCorrida.reset();
  await cargarCorridas();
  await cargarResumen();
});

async function cargarResumen() {
  const res = await fetch("/api/resumen");
  if (!res.ok) return;
  const r = await res.json();
  resumenMetricas.textContent =
    `Bins registrados: ${r.total_bins} (${r.kilos_netos_bins} kg netos) · ` +
    `Corridas: ${r.total_corridas} (Entrada: ${r.kilos_entrada_total} kg / Pellet: ${r.kilos_pellet_total} kg) · ` +
    `Alertas (>8%): ${r.corridas_alerta}`;
}

async function cargarAuditoria() {
  const res = await fetch("/api/auditoria");
  if (!res.ok) return;
  const data = await res.json();

  tablaAlertasJefe.innerHTML = "";
  if (!data.alertas || data.alertas.length === 0) {
    tablaAlertasJefe.innerHTML = `<tr><td colspan="6">No hay corridas con alerta (&gt;8%).</td></tr>`;
  } else {
    data.alertas.forEach((a) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${a.codigo_corrida}</strong></td>
        <td>${a.kilos_entrada}</td>
        <td>${a.kilos_pellet}</td>
        <td><strong>${a.porcentaje_merma}%</strong></td>
        <td>${a.causal_tecnica || "-"}</td>
        <td>${a.creado_en}</td>
      `;
      tablaAlertasJefe.appendChild(tr);
    });
  }

  tablaLogsJefe.innerHTML = "";
  if (!data.logs || data.logs.length === 0) {
    tablaLogsJefe.innerHTML = `<tr><td colspan="4">Sin registros de auditoría.</td></tr>`;
  } else {
    data.logs.forEach((l) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${l.accion}</strong></td>
        <td>${l.detalle}</td>
        <td>${l.usuario_rol}</td>
        <td>${l.fecha_hora}</td>
      `;
      tablaLogsJefe.appendChild(tr);
    });
  }
}

cargarEstado();