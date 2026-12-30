// Calculadora de impresión 3D - lógica de cálculo en tiempo real
(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };

  // --- Persistencia local ---
  var STORAGE_KEY = "soan3d_calculadora_v1";
  function cargar() {
    try { return JSON.parse(localStorage.getItem(STORAGE_KEY)) || {}; } catch (e) { return {}; }
  }
  function guardar(obj) {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(obj)); } catch (e) {}
  }

  // --- Recoger todos los inputs ---
  // Lee un campo de tiempo en formato "hh:mm" o solo minutos (p. ej. 150)
  function leerTiempoMin() {
    var t = $("c_tiempo").value.trim();
    if (!t) return 0;
    if (t.indexOf(":") >= 0) {
      var parts = t.split(":");
      var h = parseFloat(parts[0]) || 0;
      var m = parseFloat(parts[1]) || 0;
      return h * 60 + m;
    }
    return parseFloat(t) || 0;
  }

  function recoger() {
    var num = function (id) { var v = parseFloat($(id).value); return isNaN(v) ? 0 : v; };
    var sel = $("c_filamento");
    var selCoste = 0;
    if (sel && sel.selectedIndex >= 0) {
      var opt = sel.options[sel.selectedIndex];
      selCoste = opt && opt.getAttribute("data-coste") ? parseFloat(opt.getAttribute("data-coste")) : 0;
    }
    var precioBobina = num("c_precio_bobina");
    var pesoBobina = num("c_peso_bobina");
    if (precioBobina > 0 && pesoBobina > 0) selCoste = precioBobina / pesoBobina;

    var d = {
      filamento_id: sel ? (sel.value || null) : null,
      coste_por_gramo: selCoste,
      peso_gramos: num("c_peso"),
      tiempo_minutos: leerTiempoMin(),
      piezas_por_placa: Math.max(1, parseInt($("c_piezas_placa").value) || 1),
      numero_placas: Math.max(1, parseInt($("c_placas").value) || 1),
      purga_gramos: num("c_purga"),
      margen_fallos: num("c_merma") / 100,
      herrajes_extras: num("c_extras"),
      consumo_w: num("c_consumo"),
      precio_luz: num("c_precio_luz"),
      desgaste_maquina: num("c_desgaste"),
      consumo_boquilla: num("c_boquilla"),
      consumo_placa: num("c_placa"),
      consumo_mantenimiento: num("c_mantenimiento"),
      tarifa_personal: num("c_tarifa"),
      tiempo_preparacion_min: num("c_prep"),
      tiempo_acabado_min: num("c_acabado"),
      tiempo_gestion_min: num("c_gestion"),
      riesgo_fallo: num("c_riesgo") / 100,
      margen_sobre_venta: num("c_margen") / 100,
      iva: num("c_iva") / 100,
      c_tiempo: $("c_tiempo") ? $("c_tiempo").value : "",
      con_iva: $("c_con_iva") ? $("c_con_iva").checked : false,
      redondear: $("c_redondear") ? $("c_redondear").checked : false,
    };
    return d;
  }

  function fmt(v) {
    return (v || 0).toLocaleString("es-ES", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function redondear(v) {
    if (!$("c_redondear") || !$("c_redondear").checked) return v;
    return Math.round(v * 2) / 2;
  }

  // --- Cálculo en el cliente (replica el motor backend) ---
  function calcularCliente(d) {
    var piezasPorPlaca = d.piezas_por_placa;
    var placas = d.numero_placas;
    var piezas = piezasPorPlaca * placas;
    var horas = (d.tiempo_minutos / 60) * placas;

    var costeMat = d.peso_gramos * piezas * (1 + d.margen_fallos) + d.purga_gramos * placas;
    costeMat *= d.coste_por_gramo;
    var costeElec = horas * (d.consumo_w / 1000) * d.precio_luz;
    var costeDesgaste = horas * d.desgaste_maquina;
    var costeConsum = horas * (d.consumo_boquilla + d.consumo_placa + d.consumo_mantenimiento);
    var costeTiempo = ((d.tiempo_preparacion_min * placas + d.tiempo_acabado_min * piezas + d.tiempo_gestion_min) / 60) * d.tarifa_personal;
    var costeExtras = d.herrajes_extras * piezas;
    var costeBase = costeMat + costeElec + costeDesgaste + costeConsum + costeTiempo + costeExtras;
    var costeRiesgo = (costeMat + costeElec + costeDesgaste + costeConsum) * d.riesgo_fallo;
    var costeTotal = costeBase + costeRiesgo;

    var margen = d.margen_sobre_venta;
    var precio = costeTotal / (1 - margen);
    var precioPieza = precio / piezas;
    var beneficio = precio - costeTotal;
    var benefPieza = beneficio / piezas;
    var margenReal = precio ? beneficio / precio : 0;
    var benefHora = horas ? beneficio / horas : 0;

    var precioFinal = d.con_iva ? precio * (1 + d.iva) : precio;
    var precioPiezaFinal = precioFinal / piezas;
    var precioPiezaRedon = redondear(precioPiezaFinal);
    var totalFinal = precioPiezaRedon * piezas;

    return {
      piezas: piezas, horas: horas, costeTotal: costeTotal, costePieza: costeTotal / piezas,
      precioPieza: precioPiezaFinal, total: totalFinal, beneficio: beneficio,
      benefHora: benefHora, margenReal: margenReal,
      costeMat: costeMat, costeElec: costeElec, costeDesgaste: costeDesgaste,
      costeConsum: costeConsum, costeTiempo: costeTiempo, costeExtras: costeExtras,
      costeRiesgo: costeRiesgo, precioSinIVA: precio, precioConIVA: precio * (1 + d.iva),
      conIva: d.con_iva,
    };
  }

  // Conceptos del desglose (color, nombre, importe). La barra representa el
  // precio de venta = costes + beneficio.
  function conceptosDesglose(r) {
    return [
      { c: "#6BA358", n: "Material", v: r.costeMat },
      { c: "#FFD166", n: "Electricidad", v: r.costeElec },
      { c: "#FF94B8", n: "Desgaste máquina", v: r.costeDesgaste },
      { c: "#C5B9E5", n: "Consumibles", v: r.costeConsum },
      { c: "#5DD3D3", n: "Tu tiempo", v: r.costeTiempo },
      { c: "#9C968C", n: "Extras", v: r.costeExtras },
      { c: "#EF5B5B", n: "Riesgo de fallo", v: r.costeRiesgo },
      { c: "#3ec98c", n: "Beneficio", v: r.beneficio },
    ];
  }

  function desgloseHTML(r) {
    var items = conceptosDesglose(r);
    var total = items.reduce(function (s, it) { return s + Math.max(0, it.v); }, 0);
    // Barra apilada: solo segmentos con valor > 0
    var barra = items
      .filter(function (it) { return it.v > 0.0005; })
      .map(function (it) {
        var pct = total ? (Math.max(0, it.v) / total * 100) : 0;
        return "<div class=\"bar-seg\" style=\"background:" + it.c + ";width:" + pct + "%\" title=\"" + it.n + " · " + fmt(it.v) + " €\"></div>";
      })
      .join("");
    // Leyenda
    var leyenda = items.map(function (it) {
      return "<div class=\"bar-legend__item\">" +
        "<span class=\"bar-legend__dot\" style=\"background:" + it.c + "\"></span>" +
        "<span class=\"bar-legend__name\">" + it.n + "</span>" +
        "<span class=\"bar-legend__val\">" + fmt(it.v) + " €" + "</span>" +
        "</div>";
    }).join("");

    return "<div class=\"bar-stack\">" + (barra || "") + "</div>" +
      "<div class=\"bar-legend\">" + leyenda + "</div>" +
      "<div class=\"calc-row total\"><span><b>Precio de venta</b></span><span><b>" + fmt(total) + " €</b></span></div>" +
      "<div class=\"calc-row\"><span>Piezas totales</span><span>" + r.piezas + "</span></div>" +
      "<div class=\"calc-row\"><span>Horas totales</span><span>" + r.horas.toFixed(2) + " h</span></div>";
  }

  // --- Renderizar resultados ---
  function render(r) {
    $("r_precio_pieza").textContent = fmt(r.precioPieza) + " €";
    $("r_total").textContent = fmt(r.total) + " €";
    $("r_coste_pieza").textContent = fmt(r.costePieza) + " €";
    $("r_beneficio_hora").textContent = fmt(r.benefHora) + " €/h";
    $("r_margen").textContent = (r.margenReal * 100).toFixed(1) + " %";
    $("r_beneficio").textContent = fmt(r.beneficio) + " €";
    $("r_desglose").innerHTML = desgloseHTML(r);
  }

  function recalcular() {
    var d = recoger();
    guardar(d);
    var r = calcularCliente(d);
    render(r);
    return r;
  }

  // --- Copiar desglose ---
  function copiarDesglose(r) {
    var lineas = [
      "SOAN 3D - Presupuesto",
      "Piezas: " + r.piezas,
      "Horas: " + r.horas.toFixed(2) + " h",
      "Coste total: " + fmt(r.costeTotal) + " €",
      "Coste/pieza: " + fmt(r.costePieza) + " €",
      "Precio/pieza: " + fmt(r.precioPieza) + " €",
      "Total: " + fmt(r.total) + " €",
      "Margen real: " + (r.margenReal * 100).toFixed(1) + " %",
    ];
    var texto = lineas.join("\n");
    if (navigator.clipboard) {
      navigator.clipboard.writeText(texto).then(function () {
        $("btnCopiar").textContent = "✅ Copiado";
        setTimeout(function () { $("btnCopiar").textContent = "📋 Copiar desglose"; }, 2000);
      });
    } else {
      prompt("Copia el desglose:", texto);
    }
  }

  // --- Guardar como producto ---
  function abrirModal() {
    var d = recoger();
    if (!d.peso_gramos || !d.tiempo_minutos) {
      alert("Introduce al menos peso y tiempo para guardar el producto.");
      return;
    }
    $("g_nombre").value = "";
    $("modalGuardar").style.display = "flex";
    setTimeout(function () { $("g_nombre").focus(); }, 100);
  }

  function guardarProducto() {
    var nombre = $("g_nombre").value.trim();
    if (!nombre) { $("g_nombre").focus(); return; }
    var d = recoger();
    d.nombre = nombre;

    fetch("/api/calculadora/guardar-producto", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(d),
    })
      .then(function (res) { return res.json().then(function (j) { return { ok: res.ok, j: j }; }); })
      .then(function (r) {
        if (r.ok && r.j.id) {
          $("modalGuardar").style.display = "none";
          window.location.href = "/productos/" + r.j.id;
        } else {
          alert(r.j.error || "Error al guardar el producto.");
        }
      })
      .catch(function () { alert("Error de conexión al guardar."); });
  }

  // --- Init ---
  document.addEventListener("DOMContentLoaded", function () {
    var campos = document.querySelectorAll("#calcResults input, .calc-form input, .calc-form select");
    // Restaurar valores guardados
    var guardado = cargar();
    if (guardado) {
      Object.keys(guardado).forEach(function (k) {
        var el = $(k);
        if (el) {
          if (el.type === "checkbox") el.checked = !!guardado[k];
          else if (k === "piezas_por_placa" || k === "numero_placas") el.value = guardado[k];
          else if (guardado[k] !== null && guardado[k] !== undefined) el.value = guardado[k];
        }
      });
    }
    // Escuchar cambios
    campos.forEach(function (el) {
      el.addEventListener("input", function () { recalcular(); });
      el.addEventListener("change", function () { recalcular(); });
    });
    $("btnGuardar").addEventListener("click", abrirModal);
    $("btnConfirmarGuardar").addEventListener("click", guardarProducto);
    $("btnCopiar").addEventListener("click", function () { copiarDesglose(recalcular()); });
    recalcular();
  });
})();
