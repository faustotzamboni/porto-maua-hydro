(function () {
"use strict";
var D = JSON.parse(document.getElementById("dados").textContent);
var H = 3600000, DIA = 24 * H, FUSO = -3 * H;
var SEM = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
var MES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
var COR = { obs: "#17202a", prev: "#1766b0", faixa: "#d3e3f3", seco: "#b06a00", parada: "#b3261e", zona: "#fcebea",
  atencao: "#b07d1a", fio: "#e3e7ea", dia: "#c6cdd3", texto: "#55606c", vazio: "#eceeef" };

// ---------- datas, sempre na hora de Brasília ----------
function loc(t) { return new Date(t + FUSO); }
function dois(n) { return (n < 10 ? "0" : "") + n; }
function meiaNoite(t) { return Math.floor((t + FUSO) / DIA) * DIA - FUSO; }
function ddmm(t) { var d = loc(t); return dois(d.getUTCDate()) + "/" + dois(d.getUTCMonth() + 1); }
function semana(t) { return SEM[loc(t).getUTCDay()]; }
function hora(t) { var d = loc(t), m = d.getUTCMinutes(); return d.getUTCHours() + "h" + (m ? dois(m) : ""); }
function dataLonga(t) { var d = loc(t); return d.getUTCDate() + " " + MES[d.getUTCMonth()] + " " + d.getUTCFullYear(); }
function cm(v) { return Math.round(v) + " cm"; }
function pct(p) { return p < 0.005 ? "menos de 1%" : Math.round(p * 100) + "%"; }

// ---------- série de hora em hora ----------
function Serie(t0, v) { this.t0 = t0; this.v = v; }
Serie.prototype.fim = function () { return this.t0 + (this.v.length - 1) * H; };
Serie.prototype.em = function (t) { var i = Math.round((t - this.t0) / H); return i >= 0 && i < this.v.length ? this.v[i] : null; };
Serie.prototype.pontos = function (a, b) {
  var out = [], i = Math.max(0, Math.ceil((a - this.t0) / H)), n = Math.min(this.v.length - 1, Math.floor((b - this.t0) / H));
  for (; i <= n; i++) out.push([this.t0 + i * H, this.v[i]]);
  return out;
};
Serie.prototype.maximo = function (a, b) {
  var m = null;
  this.pontos(a, b).forEach(function (p) { if (p[1] !== null && (!m || p[1] > m[1])) m = p; });
  return m;
};

// ---------- desenho ----------
function linha(x1, y1, x2, y2, cor, extra) {
  return '<line x1="' + x1.toFixed(1) + '" y1="' + y1.toFixed(1) + '" x2="' + x2.toFixed(1) + '" y2="' + y2.toFixed(1) +
    '" stroke="' + cor + '" ' + (extra || "") + "/>";
}
function texto(s, x, y, o) {
  o = o || {};
  return '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-size="' + (o.tam || 13) + '" fill="' + (o.cor || COR.texto) +
    '" text-anchor="' + (o.anc || "start") + '" font-weight="' + (o.peso || 400) + '"' +
    (o.halo === false ? "" : ' stroke="#fff" stroke-width="4" stroke-linejoin="round" paint-order="stroke"') + ">" + s + "</text>";
}

function eixoTempo(a, b, x, y0, y1, larg) {
  var out = "", dias = (b - a) / DIA, ppd = larg / dias, t, d, passo;
  function rot(s, px, y, o) { o = o || {}; o.anc = "middle"; o.halo = false; out += texto(s, px, y, o); }
  if (dias <= 13 && ppd >= 40) {
    for (t = meiaNoite(a); t < b; t += DIA) {
      if (t > a) out += linha(x(t), y0, x(t), y1 + 6, COR.dia);
      var ini = Math.max(a, t), fim = Math.min(b, t + DIA), w = x(fim) - x(ini), meio = (x(ini) + x(fim)) / 2;
      var hoje = meiaNoite(Date.now()) === t, longo = semana(t) + " " + ddmm(t);
      if (w >= 74) rot(hoje ? "hoje " + ddmm(t) : longo, meio, y1 + 38, { cor: COR.obs, peso: 650 });
      // Dia cortado na ponta do gráfico: cabe se o centro do vizinho ficar a 44 px.
      else if (w >= Math.min(42, Math.max(30, 88 - ppd))) rot(hoje ? "hoje" : semana(t) + " " + dois(loc(t).getUTCDate()), meio, y1 + 38, { cor: COR.obs, peso: 650 });
      (ppd >= 104 ? [6, 12, 18] : ppd >= 40 ? [12] : []).forEach(function (h) {
        var th = t + h * H;
        if (th <= a + 2 * H || th >= b - 2 * H) return;
        out += linha(x(th), y1, x(th), y1 + 4, COR.dia);
        rot(h + "h", x(th), y1 + 18);
      });
    }
  } else if (dias <= 100) {
    passo = [1, 2, 3, 5, 7, 10, 15].filter(function (p) { return p * ppd >= 50; })[0] || 15;
    for (t = meiaNoite(b); t > a; t -= passo * DIA) {
      if (t - a < 0.4 * passo * DIA || b - t < 14 / ppd * DIA) continue;
      out += linha(x(t), y0, x(t), y1 + 5, COR.fio); rot(ddmm(t), x(t), y1 + 20);
    }
  } else if (dias <= 900) {
    passo = [1, 2, 3, 6].filter(function (p) { return p * 30 * ppd >= 38; })[0] || 6;
    d = loc(a);
    for (var m = 0; m < 40; m++) {
      t = Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + m, 1) - FUSO;
      var mm = loc(t).getUTCMonth();
      if (t <= a || t >= b || mm % passo) continue;
      out += linha(x(t), y0, x(t), y1 + 5, mm ? COR.fio : COR.dia);
      rot(MES[mm], x(t), y1 + 20);
      if (mm === 0) rot(String(loc(t).getUTCFullYear()), x(t), y1 + 38, { cor: COR.obs, peso: 650 });
    }
  } else {
    for (var ano = loc(a).getUTCFullYear(); ano <= loc(b).getUTCFullYear(); ano++) {
      t = Date.UTC(ano, 0, 1) - FUSO;
      if (t > a) out += linha(x(t), y0, x(t), y1 + 5, COR.dia);
      var i = Math.max(a, t), f = Math.min(b, Date.UTC(ano + 1, 0, 1) - FUSO);
      if (x(f) - x(i) >= 30) rot(String(ano), (x(i) + x(f)) / 2, y1 + 20);
    }
  }
  return out;
}

// Linha que quebra onde faltou leitura. Com mais pontos que pixels, guarda o mínimo e o máximo de cada pixel.
function caminhos(pts, x, y, larg, folga) {
  var partes = [], cur = [], ultimo = null, denso = pts.length > 1.5 * larg, balde = null;
  function solta() {
    if (!balde) return;
    var p = balde.tmin <= balde.tmax ? [balde.min, balde.max] : [balde.max, balde.min];
    cur.push(balde.x + "," + y(p[0]).toFixed(1));
    if (balde.min !== balde.max) cur.push(balde.x + "," + y(p[1]).toFixed(1));
    balde = null;
  }
  pts.forEach(function (p) {
    if (p[1] === null) return;
    if (ultimo !== null && p[0] - ultimo > folga) { solta(); partes.push(cur); cur = []; }
    ultimo = p[0];
    if (!denso) { cur.push(x(p[0]).toFixed(1) + "," + y(p[1]).toFixed(1)); return; }
    var px = Math.round(x(p[0]));
    if (balde && balde.x !== px) solta();
    if (!balde) balde = { x: px, min: p[1], max: p[1], tmin: p[0], tmax: p[0] };
    if (p[1] < balde.min) { balde.min = p[1]; balde.tmin = p[0]; }
    if (p[1] > balde.max) { balde.max = p[1]; balde.tmax = p[0]; }
  });
  solta(); partes.push(cur);
  return partes.filter(function (c) { return c.length; });
}

function Grafico(host, monta) {
  var svgNS = host.querySelector(".tela"), dica = host.querySelector(".dica"), est = null, pos = null;
  function desenha() {
    var W = Math.floor(host.clientWidth);
    if (!W) return;
    var o = monta(W), alt = o.altura || (W < 560 ? 270 : 330), esq = 50, dir = 10, cima = 12, H0 = cima + alt;
    var lo = Infinity, hi = -Infinity;
    function conta(v) { if (v !== null && isFinite(v)) { if (v < lo) lo = v; if (v > hi) hi = v; } }
    o.linhas.forEach(function (l) { l.pts.forEach(function (p) { conta(p[1]); }); });
    (o.faixa || []).forEach(function (p) { conta(p[1]); conta(p[2]); });
    if (!isFinite(lo)) { lo = 100; hi = 500; }
    var teto = hi + Math.max(40, (hi - lo) * (o.marcas && o.marcas.length ? 0.13 : 0.05));
    lo = Math.max(0, Math.floor((lo - 30) / 50) * 50); hi = Math.max(D.para + 80, Math.ceil(teto / 50) * 50);
    // Falta de leitura menor que isso não quebra a linha: 6 h, ou um pixel e meio quando o período é longo.
    var folga = Math.max(6 * H, 1.5 * (o.b - o.a) / (W - esq - dir));
    function x(t) { return esq + (W - esq - dir) * (t - o.a) / (o.b - o.a); }
    function y(v) { return cima + alt * (hi - v) / (hi - lo); }
    var s = '<svg viewBox="0 0 ' + W + " " + (H0 + 46) + '" height="' + (H0 + 46) + '" aria-hidden="true">';
    if (o.vazios) {
      var ult = null;
      var falta = function (t1, t2) {
        if (t2 - t1 <= folga || x(t2) - x(t1) < 2) return;
        s += '<rect x="' + x(t1).toFixed(1) + '" y="' + cima + '" width="' + (x(t2) - x(t1)).toFixed(1) + '" height="' + alt + '" fill="' + COR.vazio + '"/>';
        if (x(t2) - x(t1) > 86) s += texto("sem leitura", (x(t1) + x(t2)) / 2, H0 - 10, { anc: "middle", halo: false });
      };
      o.linhas[0].pts.forEach(function (p) { if (p[1] === null) return; falta(ult === null ? o.a : ult, p[0]); ult = p[0]; });
      falta(ult === null ? o.a : ult, Math.min(o.b, o.linhas[0].fim || o.b));
    }
    s += '<rect x="' + esq + '" y="' + cima + '" width="' + (W - esq - dir) + '" height="' + (y(D.para) - cima).toFixed(1) + '" fill="' + COR.zona + '"/>';
    // Eixo como a régua do porto: blocos pretos e brancos, número a cada metro.
    var passo = hi - lo > 1300 ? 200 : 100, bloco = [10, 20, 50, 100].filter(function (b) { return b * alt / (hi - lo) >= 6; })[0] || 100, v;
    for (v = Math.ceil(lo / passo) * passo; v <= hi; v += passo) {
      if (v !== D.para) s += linha(esq, y(v), W - dir, y(v), COR.fio);
      s += texto(String(v), esq - 16, y(v) + 4.5, { anc: "end", halo: false, cor: v === D.para ? COR.parada : COR.texto, peso: v === D.para ? 700 : 400 });
    }
    for (v = lo; v < hi; v += bloco) {
      if (Math.round(v / bloco) % 2) continue;
      var topo = y(Math.min(hi, v + bloco));
      s += '<rect x="' + (esq - 11) + '" y="' + topo.toFixed(1) + '" width="8" height="' + (y(v) - topo).toFixed(1) + '" fill="' + COR.obs + '"/>';
    }
    s += '<rect x="' + (esq - 11) + '" y="' + cima + '" width="8" height="' + alt + '" fill="none" stroke="' + COR.obs + '"/>';
    s += eixoTempo(o.a, o.b, x, cima, H0, W - esq - dir);
    if (o.faixa && o.faixa.length) {
      var blocos = [[]];
      o.faixa.forEach(function (p, i) { if (i && p[0] - o.faixa[i - 1][0] > 6 * H) blocos.push([]); blocos[blocos.length - 1].push(p); });
      blocos.forEach(function (bl) {
        var cimaP = bl.map(function (p) { return x(p[0]).toFixed(1) + "," + y(p[2]).toFixed(1); });
        var baixoP = bl.slice().reverse().map(function (p) { return x(p[0]).toFixed(1) + "," + y(p[1]).toFixed(1); });
        s += '<polygon fill="' + COR.faixa + '" fill-opacity="0.8" points="' + cimaP.concat(baixoP).join(" ") + '"/>';
      });
    }
    // Rótulo da linha de referência no lugar por onde menos curva passa, começando pela esquerda.
    function referencia(v, s1, larg, dy, op) {
      var yy = y(v) + dy, melhor = null, passos = 8, sobra = W - dir - 6 - larg - esq - 6;
      for (var i = 0; i <= passos; i++) {
        var x0 = esq + 6 + sobra * i / passos, n = 0, dentro = o.agora && x(o.agora) > x0 - 4 && x(o.agora) < x0 + larg + 4 ? 1 : 0;
        o.linhas.forEach(function (c) { c.pts.forEach(function (p, k) {
          if (p[1] === null || x(p[0]) < x0 - 4 || x(p[0]) > x0 + larg + 4) return;
          var ant = k && c.pts[k - 1][1] !== null ? c.pts[k - 1][1] : p[1];
          if (Math.min(y(p[1]), y(ant)) < yy + 6 && Math.max(y(p[1]), y(ant)) > yy - 16) n++;
        }); });
        if (!melhor || n + dentro < melhor.n) melhor = { n: n + dentro, x: x0 };
      }
      return texto(s1, melhor.x, yy, op);
    }
    var curto = W < 560;
    if (o.atencao) {
      s += linha(esq, y(D.atencao), W - dir, y(D.atencao), COR.atencao, 'stroke-dasharray="6 4"');
      s += referencia(D.atencao, curto ? "atenção" : D.atencao + " cm, atenção", curto ? 48 : 98, 16, {});
    }
    s += linha(esq, y(D.para), W - dir, y(D.para), COR.parada, 'stroke-width="1.8"');
    s += referencia(D.para, curto ? "balsa parada" : D.para + " cm, balsa parada", curto ? 82 : 134, -7, { cor: COR.parada, peso: 650, halo: false });
    if (o.agora) {
      s += linha(x(o.agora), cima, x(o.agora), H0, COR.obs, 'stroke-width="1.2"');
      s += texto("medido", x(o.agora) - 7, H0 - 9, { anc: "end" }) + texto("previsto", x(o.agora) + 7, H0 - 9);
    }
    o.linhas.forEach(function (l) {
      caminhos(l.pts, x, y, W - esq - dir, folga).forEach(function (c) {
        if (c.length === 1) c.push(c[0]);
        s += '<polyline fill="none" stroke="' + l.cor + '" stroke-width="' + (l.larg || 2.4) + '" stroke-linejoin="round" stroke-linecap="round"' +
          (l.traco ? ' stroke-dasharray="' + l.traco + '"' : "") + ' points="' + c.join(" ") + '"/>';
      });
    });
    (o.marcas || []).forEach(function (m) {
      var mx = x(m.t), my = y(m.v), w = m.txt.length * 7.6, anc = "middle", tx = mx;
      if (m.lado === "esq") { anc = "end"; tx = mx - 9; } else if (mx + w / 2 > W - dir) { anc = "end"; tx = W - dir; }
      else if (mx - w / 2 < esq) { anc = "start"; tx = esq + 3; }
      s += '<circle cx="' + mx.toFixed(1) + '" cy="' + my.toFixed(1) + '" r="5" fill="' + m.cor + '" stroke="#fff" stroke-width="2"/>';
      s += texto(m.txt, tx, m.baixo ? my + 22 : my - 12, { anc: anc, cor: COR.obs, peso: 700, tam: 14 });
    });
    s += '<g class="cursor" style="display:none"><line y1="' + cima + '" y2="' + H0 + '" stroke="' + COR.obs + '"/><circle r="5" fill="#fff" stroke="' + COR.obs + '" stroke-width="2.4"/></g></svg>';
    svgNS.innerHTML = s;
    est = { o: o, x: x, y: y, W: W, esq: esq, dir: dir };
    esconde();
  }
  function mostra(t) {
    if (!est) return;
    var r = est.o.ler(Math.min(est.o.b, Math.max(est.o.a, t)));
    if (!r) { esconde(); return; }
    pos = r.t;
    var g = svgNS.querySelector(".cursor"), px = est.x(r.t), l = g.querySelector("line"), c = g.querySelector("circle");
    g.style.display = ""; l.setAttribute("x1", px); l.setAttribute("x2", px);
    c.style.display = r.v === null ? "none" : ""; c.setAttribute("cx", px); if (r.v !== null) c.setAttribute("cy", est.y(r.v));
    dica.textContent = "";
    r.linhas.forEach(function (it, i) {
      var el = document.createElement(i ? "span" : "div");
      if (it.length === 1) el.textContent = it[0];
      else { var b = document.createElement("b"); b.textContent = it[0]; el.appendChild(b); el.appendChild(document.createTextNode(" " + it[1])); }
      dica.appendChild(el);
    });
    dica.hidden = false;
    var w = dica.offsetWidth, left = px + 14;
    if (left + w > est.W) left = px - 14 - w;
    dica.style.left = Math.max(0, Math.min(est.W - w, left)) + "px";
  }
  function esconde() { dica.hidden = true; pos = null; var g = svgNS.querySelector(".cursor"); if (g) g.style.display = "none"; }
  function tempo(ev) { var c = host.getBoundingClientRect(); return est.o.a + (est.o.b - est.o.a) * (ev.clientX - c.left - est.esq) / (est.W - est.esq - est.dir); }
  host.addEventListener("pointermove", function (ev) { if (est) mostra(tempo(ev)); });
  host.addEventListener("pointerdown", function (ev) { if (est) mostra(tempo(ev)); });
  host.addEventListener("pointerleave", function (ev) { if (ev.pointerType === "mouse") esconde(); });
  host.addEventListener("click", function (ev) { if (est && est.o.clique) est.o.clique(tempo(ev)); });
  host.addEventListener("blur", esconde);
  host.addEventListener("keydown", function (ev) {
    if (est && ev.key === "Enter" && est.o.clique && pos !== null) { est.o.clique(pos); return; }
    if (!est || (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight" && ev.key !== "Escape")) return;
    ev.preventDefault();
    if (ev.key === "Escape") { esconde(); return; }
    var p = Math.max(H, Math.round((est.o.b - est.o.a) / 72 / H) * H);
    mostra((pos === null ? est.o.agora || est.o.b : pos) + (ev.key === "ArrowLeft" ? -p : p));
  });
  document.addEventListener("pointerdown", function (ev) { if (!host.contains(ev.target)) esconde(); });
  new ResizeObserver(desenha).observe(host);
  desenha();
  return { desenha: desenha };
}

// ---------- idade da leitura ----------
(function () {
  var el = document.getElementById("idade"), iso = el && el.getAttribute("data-lido");
  if (!iso) return;
  var min = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  el.textContent += min < 90 ? " Há " + min + " min." : min < 2880 ? " Há " + Math.round(min / 60) + " h." : " Há " + Math.round(min / 1440) + " dias.";
  if (min > 180) document.getElementById("aviso-atraso").hidden = false;
})();

var obs = D.obs ? new Serie(D.obs.t0, D.obs.v) : new Serie(D.emitido, []);

// ---------- próximos três dias ----------
(function () {
  var host = document.getElementById("g-previsao");
  if (!host) return;
  var prev = D.prev.map(function (p) { return { t: D.emitido + p[0] * H, lo: p[1], m: p[2], hi: p[3], c: p[4], s: p[5] }; });
  Grafico(host, function (W) {
    var a = D.emitido - (W < 560 ? 36 : 72) * H, b = prev.length ? prev[prev.length - 1].t : D.emitido + 6 * H;
    var med = obs.pontos(a, D.emitido + H);
    if (D.agora && (!med.length || D.agora[0] > med[med.length - 1][0])) med.push(D.agora);
    var linhas = [{ pts: med, cor: COR.obs }], marcas = [], seco = prev.filter(function (p) { return p.s !== null; });
    if (seco.length) {
      var antes = prev.filter(function (p) { return p.t < seco[0].t; }).slice(-1).map(function (p) { return [p.t, p.m]; });
      linhas.push({ pts: antes.concat(seco.map(function (p) { return [p.t, p.s]; })), cor: COR.seco, traco: "7 5" });
    }
    linhas.push({ pts: prev.map(function (p) { return [p.t, p.m]; }), cor: COR.prev, larg: 3 });
    if (D.agora) marcas.push({ t: D.agora[0], v: D.agora[1], txt: cm(D.agora[1]), cor: COR.obs, lado: "esq", baixo: med.some(function (p) { return p[1] !== null && p[0] >= D.agora[0] - 12 * H && p[1] > D.agora[1] + 4; }) });
    if (prev.length) {
      var topo = prev.reduce(function (m, p) { return p.m > m.m ? p : m; }), fim = prev[prev.length - 1];
      if (topo.t - D.emitido > 8 * H) marcas.push({ t: topo.t, v: topo.m, txt: "até " + cm(topo.m), cor: COR.prev });
      else marcas.push({ t: fim.t, v: fim.m, txt: cm(fim.m), cor: COR.prev });
    }
    return { a: a, b: b, agora: prev.length ? D.emitido : 0, linhas: linhas, marcas: marcas, atencao: true,
      faixa: prev.map(function (p) { return [p.t, p.lo, p.hi]; }),
      ler: function (t) {
        if (t <= D.emitido || !prev.length) {
          var perto = med.filter(function (p) { return p[1] !== null; }).reduce(function (m, p) { return !m || Math.abs(p[0] - t) < Math.abs(m[0] - t) ? p : m; }, null);
          return perto && { t: perto[0], v: perto[1], linhas: [[semana(perto[0]) + " " + ddmm(perto[0]) + ", " + hora(perto[0])], [cm(perto[1]), "na régua"]] };
        }
        var p = prev.reduce(function (m, q) { return Math.abs(q.t - t) < Math.abs(m.t - t) ? q : m; });
        var l = [[semana(p.t) + " " + ddmm(p.t) + ", " + hora(p.t)], [cm(p.m), "previsto"], [Math.round(p.lo) + " a " + cm(p.hi), "faixa provável"], [pct(p.c), "de estar acima de 800"]];
        if (p.s !== null) l.push([cm(p.s), "se não chover"]);
        return { t: p.t, v: p.m, linhas: l };
      } };
  });
})();

// ---------- previsto e real ----------
(function () {
  var host = document.getElementById("g-placar");
  if (!host || !D.placar) return;
  var campos = document.querySelectorAll('input[name="antes"]'), frase = document.getElementById("placar-frase");
  function escolhido() { var c = "24"; campos.forEach(function (i) { if (i.checked) c = i.value; }); return c; }
  var g = Grafico(host, function () {
    var k = escolhido(), pts = D.placar[k].pts.map(function (p) { return [p[0] * H, p[1], p[2], p[3]]; });
    var a = D.placar_ini, b = D.placar_fim, real = obs.pontos(a, b);
    return { a: a, b: b, faixa: pts.map(function (p) { return [p[0], p[2], p[3]]; }),
      linhas: [{ pts: pts, cor: COR.prev, larg: 2.4 }, { pts: real, cor: COR.obs, larg: 2.6 }],
      ler: function (t) {
        t = Math.round(t / H) * H;
        var v = obs.em(t), p = pts.reduce(function (m, q) { return Math.abs(q[0] - t) < Math.abs(m[0] - t) ? q : m; });
        var l = [[semana(t) + " " + ddmm(t) + ", " + hora(t)]];
        if (v !== null) l.push([cm(v), "na régua"]);
        if (Math.abs(p[0] - t) <= H) { l.push([cm(p[1]), "previsto " + k + " h antes"]); if (v !== null) l.push([(p[1] >= v ? "+" : "−") + Math.abs(Math.round(p[1] - v)) + " cm", "de erro"]); }
        return l.length > 1 ? { t: t, v: v, linhas: l } : null;
      } };
  });
  campos.forEach(function (i) { i.addEventListener("change", function () { frase.textContent = D.placar[escolhido()].frase; g.desenha(); }); });
  frase.textContent = D.placar[escolhido()].frase;
})();

// ---------- histórico ----------
(function () {
  var host = document.getElementById("g-historico");
  if (!host) return;
  var serie = obs, completa = false, pedido = null, rotulo = document.getElementById("hist-janela");
  var antes = document.getElementById("hist-antes"), depois = document.getElementById("hist-depois");
  var botoes = document.querySelectorAll(".periodos button");
  var est = { dur: 30 * DIA, fim: obs.fim() };
  function inicio() { return completa ? serie.t0 : D.hist_ini; }
  function ajusta() {
    var ult = obs.fim();
    if (est.dur === null || est.dur >= ult - inicio()) { est.a = inicio(); est.b = ult; return; }
    est.fim = Math.min(ult, Math.max(inicio() + est.dur, est.fim)); est.b = est.fim; est.a = est.fim - est.dur;
  }
  var g = Grafico(host, function () {
    ajusta();
    var pts = serie.pontos(est.a, est.b), m = serie.maximo(est.a, est.b), dias = (est.b - est.a) / DIA;
    rotulo.textContent = dataLonga(est.a) + " a " + dataLonga(est.b);
    antes.disabled = est.a <= inicio(); depois.disabled = est.b >= obs.fim();
    return { a: est.a, b: est.b, vazios: completa, linhas: [{ pts: pts, cor: COR.obs, larg: dias > 100 ? 1.3 : 2.2 }],
      marcas: m ? [{ t: m[0], v: m[1], txt: cm(m[1]) + " em " + ddmm(m[0]) + (dias > 300 ? "/" + loc(m[0]).getUTCFullYear() : ""), cor: COR.obs }] : [],
      clique: dias > 100 ? function (t) { vai(30 * DIA, t + 15 * DIA); } : null,
      ler: function (t) {
        if (dias > 100) {
          var d0 = meiaNoite(t), mx = serie.maximo(d0, d0 + DIA - H);
          return { t: mx ? mx[0] : t, v: mx ? mx[1] : null, linhas: [[dataLonga(t)], mx ? [cm(mx[1]), "máxima do dia"] : ["sem leitura"], ["toque para abrir o mês"]] };
        }
        t = Math.round(t / H) * H; var v = serie.em(t);
        return { t: t, v: v, linhas: [[semana(t) + " " + ddmm(t) + "/" + loc(t).getUTCFullYear() + ", " + hora(t)], v === null ? ["sem leitura"] : [cm(v), "na régua"]] };
      } };
  });
  function marca() { botoes.forEach(function (b) { var d = b.dataset.dias; b.setAttribute("aria-pressed", String(d ? est.dur === d * DIA : est.dur === null)); }); }
  function carrega() {
    if (completa) return Promise.resolve();
    if (pedido) return pedido;
    host.classList.add("espera");
    pedido = fetch("historico.json?d=" + Math.floor(D.emitido / DIA)).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (j) {
      var t0 = new Date(j.inicio).getTime(), v = j.cm.slice(), i0 = Math.round((obs.t0 - t0) / H);
      while (v.length < i0) v.push(null);
      obs.v.forEach(function (c, i) { if (c !== null || i0 + i >= v.length) v[i0 + i] = c; });
      serie = new Serie(t0, v); completa = true; host.classList.remove("espera");
    }).catch(function () { pedido = null; host.classList.remove("espera"); document.getElementById("hist-erro").hidden = false; throw new Error("historico"); });
    return pedido;
  }
  function vai(dur, fim) { carrega().then(function () { est.dur = dur; est.fim = fim || obs.fim(); marca(); g.desenha(); }, function () {}); }
  botoes.forEach(function (b) { b.addEventListener("click", function () { vai(b.dataset.dias ? b.dataset.dias * DIA : null, est.dur === null ? null : est.fim); }); });
  antes.addEventListener("click", function () { vai(est.dur, est.a); });
  depois.addEventListener("click", function () { vai(est.dur, est.b + est.dur); });
  document.querySelectorAll("[data-pico]").forEach(function (b) {
    b.addEventListener("click", function () { vai(12 * DIA, +b.dataset.pico + 6 * DIA); document.getElementById("historico").scrollIntoView(); });
  });
  var mais = document.getElementById("cheias-mais");
  if (mais) mais.addEventListener("click", function () { document.getElementById("cheias-antigas").hidden = false; mais.hidden = true; });
  if ("IntersectionObserver" in window) new IntersectionObserver(function (es, io) {
    if (es.some(function (e) { return e.isIntersecting; })) { io.disconnect(); carrega().then(g.desenha, function () {}); }
  }, { rootMargin: "600px" }).observe(host);
})();
})();
