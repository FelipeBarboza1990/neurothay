/* NeuroThay: protótipo visual estático.
   JavaScript mínimo e sem dependências: ícones, menu por perfil, abas, diálogos, avisos e gráficos em SVG.
   Nada é enviado a servidor algum; todos os dados são fictícios. */
(function () {
  'use strict';

  // ---------- Ícones (traço simples, sempre acompanhados de texto) ----------
  const ICONES = {
    inicio: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M10 21v-6h4v6"/>',
    agenda: '<rect x="3" y="4.5" width="18" height="16" rx="2"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/>',
    pessoas: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.2c2 .7 3.5 2.8 3.5 5.8"/>',
    pessoa: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/>',
    cracha: '<rect x="3" y="5" width="18" height="15" rx="2"/><circle cx="9" cy="11.5" r="2.5"/><path d="M5.5 17c.6-1.6 2-2.5 3.5-2.5s2.9.9 3.5 2.5M15 10h3.5M15 13.5h3.5"/>',
    grafico: '<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/>',
    documento: '<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
    ajustes: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    registrar: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    relogio: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    alerta: '<path d="M12 3.5 2.5 20h19z"/><path d="M12 10v4.5M12 17.2v.01"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.6v.01"/>',
    mensagem: '<path d="M4 5h16v11H9l-5 4z"/>',
    tarefas: '<path d="m3.5 6.5 2 2 3.5-3.5M3.5 16.5l2 2 3.5-3.5M13 7h8M13 17h8"/>',
    menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
    sair: '<path d="M14 4h5v16h-5"/><path d="M10 16l-4-4 4-4M6 12h11"/>',
    baixar: '<path d="M12 3.5v11.5M7 10.5l5 5 5-5M4.5 20.5h15"/>',
    cadeado: '<rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
    mais: '<path d="M12 5v14M5 12h14"/>',
    alvo: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.2"/>',
    sala: '<path d="M5 21V4h11v17M3 21h18M13 12.5v.01"/>',
    seta: '<path d="m9 5 7 7-7 7"/>',
    escudo: '<path d="M12 3 4.5 6v5.5c0 4.6 3.2 8.3 7.5 9.5 4.3-1.2 7.5-4.9 7.5-9.5V6z"/><path d="m9 12 2.2 2.2L15.5 10"/>',
    olho: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
    casa: '<path d="M4 11 12 4l8 7"/><path d="M6 10v10h12V10"/><path d="M12 20v-4"/><circle cx="12" cy="13" r="1.5"/>',
    falta: '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>',
    enviar: '<path d="M21 3 10 14M21 3l-7 18-4-7-7-4z"/>'
  };

  function injetarIcones() {
    const simbolos = Object.entries(ICONES).map(([nome, desenho]) =>
      '<symbol id="i-' + nome + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + desenho + '</symbol>'
    ).join('');
    document.body.insertAdjacentHTML('afterbegin',
      '<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" style="position:absolute;width:0;height:0;overflow:hidden">' + simbolos + '</svg>');
  }

  function icone(nome, classe) {
    return '<svg class="i' + (classe ? ' ' + classe : '') + '" aria-hidden="true" focusable="false"><use href="#i-' + nome + '"></use></svg>';
  }

  // ---------- Menu por perfil (equipe da clínica) ----------
  const PERFIS = {
    gestor: {
      nome: 'Renata Costa', papel: 'Gestora da clínica', iniciais: 'RC',
      itens: [
        { id: 'dashboard', rotulo: 'Dashboard', icone: 'inicio', href: 'dashboard.html' },
        { id: 'agenda', rotulo: 'Agenda', icone: 'agenda', href: 'agenda.html?perfil=gestor' },
        { id: 'pacientes', rotulo: 'Pacientes', icone: 'pessoas', fora: true },
        { id: 'equipe', rotulo: 'Equipe', icone: 'cracha', fora: true },
        { id: 'relatorios', rotulo: 'Relatórios', icone: 'documento', fora: true },
        { id: 'configuracoes', rotulo: 'Configurações', icone: 'ajustes', fora: true }
      ]
    },
    recepcao: {
      nome: 'Júlia Prado', papel: 'Recepção', iniciais: 'JP',
      itens: [
        { id: 'agenda', rotulo: 'Agenda', icone: 'agenda', href: 'agenda.html?perfil=recepcao' },
        { id: 'pacientes', rotulo: 'Pacientes', icone: 'pessoas', fora: true }
      ]
    },
    profissional: {
      nome: 'Ana Souza', papel: 'Fonoaudióloga · CRFa 2-00000', iniciais: 'AS',
      itens: [
        { id: 'meu-dia', rotulo: 'Meu dia', icone: 'inicio', href: 'meu-dia.html' },
        { id: 'agenda', rotulo: 'Minha agenda', icone: 'agenda', href: 'agenda.html?perfil=profissional' },
        { id: 'criancas', rotulo: 'Minhas crianças', icone: 'pessoas', href: 'crianca.html' },
        { id: 'registrar', rotulo: 'Registrar sessão', icone: 'registrar', href: 'registrar-sessao.html' }
      ]
    }
  };

  // ---------- Acesso de demonstração ----------
  // Login simulado no navegador, sem servidor: serve só para a demonstração com dados fictícios.
  // NÃO é um mecanismo de segurança; no produto real a autenticação fica na API (ver docs/09_seguranca_lgpd.md).
  const DEMO_SENHA = 'NeuroThay2026';
  const DEMO_CODIGO_2FA = '123456';
  const CONTAS_DEMO = {
    'gestor@demo.neurothay.com.br': 'gestor',
    'recepcao@demo.neurothay.com.br': 'recepcao',
    'profissional@demo.neurothay.com.br': 'profissional',
    'familia@demo.neurothay.com.br': 'responsavel'
  };
  const CHAVE_SESSAO = 'neurothay_demo_sessao';
  const HORAS_SESSAO = 8;
  const INICIO_POR_PERFIL = {
    gestor: 'dashboard.html',
    recepcao: 'agenda.html?perfil=recepcao',
    profissional: 'meu-dia.html',
    responsavel: 'portal/inicio.html'
  };
  // Páginas da equipe e perfis que podem abri-las; o portal é exclusivo do responsável.
  const PAGINAS_EQUIPE = {
    'dashboard.html': ['gestor'],
    'agenda.html': ['gestor', 'recepcao', 'profissional'],
    'meu-dia.html': ['profissional'],
    'crianca.html': ['profissional'],
    'registrar-sessao.html': ['profissional']
  };

  const noPortal = document.body.classList.contains('portal');
  const raiz = noPortal ? '../' : '';

  function sessaoAtual() {
    try {
      const s = JSON.parse(localStorage.getItem(CHAVE_SESSAO) || 'null');
      return s && s.ate > Date.now() && INICIO_POR_PERFIL[s.perfil] ? s : null;
    } catch (e) { return null; }
  }

  function verificarCredenciais(email, senha) {
    const perfil = CONTAS_DEMO[String(email).trim().toLowerCase()];
    return perfil && String(senha).trim() === DEMO_SENHA ? perfil : null;
  }

  function iniciarSessao(perfil) {
    localStorage.setItem(CHAVE_SESSAO, JSON.stringify({ perfil, ate: Date.now() + HORAS_SESSAO * 3600e3 }));
    location.replace(raiz + INICIO_POR_PERFIL[perfil]);
  }

  function encerrarSessao() { localStorage.removeItem(CHAVE_SESSAO); }

  function protegerPagina() {
    const sessao = sessaoAtual();
    const ehLogin = Boolean(document.getElementById('form-senha'));
    if (ehLogin) {
      if (sessao) location.replace(INICIO_POR_PERFIL[sessao.perfil]);
      return true;
    }
    if (!sessao) { location.replace(raiz + 'index.html'); return false; }
    const pagina = location.pathname.split('/').pop() || 'index.html';
    const permitido = noPortal ? sessao.perfil === 'responsavel' : (PAGINAS_EQUIPE[pagina] || []).includes(sessao.perfil);
    if (!permitido) { location.replace(raiz + INICIO_POR_PERFIL[sessao.perfil]); return false; }
    // "Sair" encerra a sessão de demonstração antes de voltar ao login.
    document.addEventListener('click', e => {
      const link = e.target.closest('a');
      if (link && link.textContent.trim() === 'Sair') encerrarSessao();
    });
    return true;
  }

  function perfilAtual() {
    const sessao = sessaoAtual();
    if (sessao && PERFIS[sessao.perfil]) return sessao.perfil;
    const doEndereco = new URLSearchParams(location.search).get('perfil');
    return PERFIS[doEndereco] ? doEndereco : (document.body.dataset.perfil || 'gestor');
  }

  function linkMenu(item, ativo) {
    if (item.fora) {
      return '<a href="#" class="fora" data-fora>' + icone(item.icone) + '<span>' + item.rotulo + '</span></a>';
    }
    return '<a href="' + item.href + '"' + (item.id === ativo ? ' aria-current="page"' : '') + '>' + icone(item.icone) + '<span>' + item.rotulo + '</span></a>';
  }

  function montarCasca() {
    const lateral = document.getElementById('lateral');
    if (!lateral) return;
    const chave = perfilAtual();
    const perfil = PERFIS[chave];
    const ativo = document.body.dataset.ativo;
    lateral.innerHTML =
      '<a class="marca" href="index.html">Neuro<span>Thay</span></a>' +
      '<p class="clinica">Clínica Exemplo</p>' +
      '<nav aria-label="Menu principal"><ul class="menu">' +
      perfil.itens.map(item => '<li>' + linkMenu(item, ativo) + '</li>').join('') +
      '</ul></nav>' +
      '<p class="selo-prototipo">Protótipo com dados fictícios</p>' +
      '<div class="usuario"><span class="nome">' + perfil.nome + '</span><span class="suave pequeno">' + perfil.papel + '</span>' +
      '<a href="index.html">' + icone('sair') + 'Sair</a></div>';

    const topo = document.getElementById('topo-movel');
    if (topo) {
      topo.innerHTML = '<a class="marca" href="index.html">Neuro<span>Thay</span></a>' +
        '<span class="avatar" title="' + perfil.nome + '"><span aria-hidden="true">' + perfil.iniciais + '</span><span class="so-leitor">' + perfil.nome + '</span></span>';
    }

    const barra = document.getElementById('barra-inferior');
    if (barra) {
      const visiveis = perfil.itens.slice(0, 4);
      barra.innerHTML = '<nav aria-label="Menu principal (celular)"><ul>' +
        visiveis.map(item => '<li>' + linkMenu(item, ativo) + '</li>').join('') +
        '<li><button type="button" aria-expanded="false" aria-controls="lateral" data-abrir-menu>' + icone('menu') + '<span>Menu</span></button></li>' +
        '</ul></nav>';
      const botao = barra.querySelector('[data-abrir-menu]');
      botao.addEventListener('click', () => {
        const aberta = lateral.classList.toggle('aberta');
        botao.setAttribute('aria-expanded', String(aberta));
        if (aberta) lateral.querySelector('a').focus();
      });
      document.addEventListener('keydown', e => {
        if (e.key === 'Escape' && lateral.classList.contains('aberta')) {
          lateral.classList.remove('aberta');
          botao.setAttribute('aria-expanded', 'false');
          botao.focus();
        }
      });
    }
  }

  // ---------- Portal dos responsáveis ----------
  const PORTAL = [
    { id: 'inicio', rotulo: 'Início', icone: 'inicio', href: 'inicio.html' },
    { id: 'agenda', rotulo: 'Agenda', icone: 'agenda', href: 'agenda.html' },
    { id: 'evolucao', rotulo: 'Evolução', icone: 'grafico', href: 'evolucao.html' },
    { id: 'atividades', rotulo: 'Atividades', icone: 'tarefas', href: 'atividades.html' },
    { id: 'mais', rotulo: 'Mais', icone: 'menu', href: 'mais.html' }
  ];

  function montarPortal() {
    const barra = document.getElementById('portal-barra');
    if (!barra) return;
    const ativo = document.body.dataset.ativo;
    barra.innerHTML = '<nav aria-label="Menu do portal"><ul>' + PORTAL.map(item =>
      '<li><a href="' + item.href + '"' + (item.id === ativo ? ' aria-current="page"' : '') + '>' + icone(item.icone) + '<span>' + item.rotulo + '</span></a></li>'
    ).join('') + '</ul></nav>';
  }

  // ---------- Aviso flutuante (região viva) ----------
  let temporizador;
  function avisar(mensagem) {
    let caixa = document.getElementById('notificacao');
    if (!caixa) {
      caixa = document.createElement('div');
      caixa.id = 'notificacao';
      caixa.className = 'notificacao';
      caixa.setAttribute('role', 'status');
      caixa.hidden = true;
      document.body.appendChild(caixa);
    }
    caixa.textContent = mensagem;
    caixa.hidden = false;
    clearTimeout(temporizador);
    temporizador = setTimeout(() => { caixa.hidden = true; }, 4500);
  }

  function iniciarAvisos() {
    document.addEventListener('click', e => {
      const fora = e.target.closest('[data-fora]');
      if (fora) {
        e.preventDefault();
        avisar('Esta tela não faz parte do protótipo visual.');
      }
      const abrir = e.target.closest('[data-abrir]');
      if (abrir) {
        const dialogo = document.getElementById(abrir.dataset.abrir);
        if (dialogo) dialogo.showModal();
      }
      const fechar = e.target.closest('[data-fechar]');
      if (fechar) fechar.closest('dialog').close();
    });
    document.querySelectorAll('form[data-aviso]').forEach(form => {
      form.addEventListener('submit', e => {
        e.preventDefault();
        const dialogo = form.closest('dialog');
        if (dialogo) dialogo.close();
        avisar(form.dataset.aviso);
      });
    });
  }

  // ---------- Abas acessíveis (padrão WAI-ARIA, sincronizadas com o #endereço) ----------
  function iniciarAbas() {
    document.querySelectorAll('[role="tablist"]').forEach(lista => {
      const abas = Array.from(lista.querySelectorAll('[role="tab"]'));
      function ativar(aba, focar, gravar) {
        abas.forEach(a => {
          const selecionada = a === aba;
          a.setAttribute('aria-selected', String(selecionada));
          a.tabIndex = selecionada ? 0 : -1;
          document.getElementById(a.getAttribute('aria-controls')).hidden = !selecionada;
        });
        if (focar) aba.focus();
        if (gravar) history.replaceState(null, '', '#' + aba.dataset.ancora);
        renderizarGraficos();
      }
      abas.forEach((aba, i) => {
        aba.addEventListener('click', () => ativar(aba, false, true));
        aba.addEventListener('keydown', e => {
          let alvo = i;
          if (e.key === 'ArrowRight') alvo = (i + 1) % abas.length;
          else if (e.key === 'ArrowLeft') alvo = (i - 1 + abas.length) % abas.length;
          else if (e.key === 'Home') alvo = 0;
          else if (e.key === 'End') alvo = abas.length - 1;
          else return;
          e.preventDefault();
          ativar(abas[alvo], true, true);
        });
      });
      const peloEndereco = () => abas.find(a => '#' + a.dataset.ancora === location.hash);
      ativar(peloEndereco() || abas[0], false, false);
      window.addEventListener('hashchange', () => { const a = peloEndereco(); if (a) ativar(a, false, false); });
      document.addEventListener('click', e => {
        const link = e.target.closest('a[href^="#"]');
        if (!link) return;
        const a = abas.find(x => '#' + x.dataset.ancora === link.getAttribute('href'));
        if (a) { e.preventDefault(); ativar(a, true, true); window.scrollTo(0, 0); }
      });
    });
  }

  // ---------- Gráficos em SVG ----------
  const graficos = [];
  const fmt = (v, casas) => v.toLocaleString('pt-BR', { maximumFractionDigits: casas === undefined ? 1 : casas });

  function legendaHtml(o) {
    const itens = o.series.map(s => {
      const amostra = o.tipo === 'linha'
        ? '<span class="amostra amostra--linha" style="border-top-color:' + s.cor + (s.tracejada ? ';border-top-style:dashed' : '') + '"></span>'
        : '<span class="amostra" style="background:' + s.cor + (s.contorno ? ';border:1px solid ' + s.contorno : '') + '"></span>';
      return '<li>' + amostra + s.nome + '</li>';
    });
    if (o.meta) itens.push('<li><span class="amostra amostra--meta"></span>' + o.meta.rotulo + '</li>');
    return (o.series.length > 1 || o.meta) ? '<ul class="legenda">' + itens.join('') + '</ul>' : '';
  }

  function tabelaHtml(o) {
    const unidade = o.unidade || '';
    return '<details class="tabela-dados"><summary>Ver dados em tabela</summary><div class="tabela-rolagem"><table><thead><tr><th scope="col">' + (o.rotuloEixo || 'Período') + '</th>' +
      o.series.map(s => '<th scope="col" class="num">' + s.nome + '</th>').join('') + '</tr></thead><tbody>' +
      o.rotulos.map((r, i) => '<tr><th scope="row">' + r + '</th>' + o.series.map(s =>
        '<td class="num">' + (s.valores[i] === null ? 'sem registro' : fmt(s.valores[i]) + unidade) + '</td>').join('') + '</tr>').join('') +
      '</tbody></table></div></details>';
  }

  function desenhar(registro) {
    const { el, o, area } = registro;
    const largura = area.clientWidth;
    if (!largura || largura === registro.largura) return;
    registro.largura = largura;
    const altura = o.altura || 220;
    const m = { t: 16, r: o.tipo === 'linha' ? 44 : 12, b: 34, l: 44 };
    const iw = largura - m.l - m.r;
    const ih = altura - m.t - m.b;
    const n = o.rotulos.length;
    const passo = iw / n;
    const x = i => m.l + passo * (i + 0.5);
    const y = v => m.t + ih - ((v - o.min) / (o.max - o.min)) * ih;
    const unidade = o.unidade || '';
    let svg = '<svg width="' + largura + '" height="' + altura + '" viewBox="0 0 ' + largura + ' ' + altura + '" aria-hidden="true" focusable="false">';

    o.ticks.forEach(t => {
      svg += '<line class="grade" x1="' + m.l + '" x2="' + (largura - m.r) + '" y1="' + y(t) + '" y2="' + y(t) + '"/>';
      svg += '<text x="' + (m.l - 8) + '" y="' + (y(t) + 4) + '" text-anchor="end">' + fmt(t) + unidade + '</text>';
    });
    svg += '<line class="eixo" x1="' + m.l + '" x2="' + (largura - m.r) + '" y1="' + y(o.min) + '" y2="' + y(o.min) + '"/>';
    o.rotulos.forEach((r, i) => {
      svg += '<text x="' + x(i) + '" y="' + (altura - 10) + '" text-anchor="middle">' + r + '</text>';
    });

    if (o.tipo === 'barras') {
      const grupo = Math.min(passo * 0.62, 64);
      if (o.empilhado) {
        o.rotulos.forEach((_, i) => {
          let base = 0;
          o.series.forEach(s => {
            const v = s.valores[i] || 0;
            if (!v) return;
            svg += '<rect x="' + (x(i) - grupo / 2) + '" y="' + y(base + v) + '" width="' + grupo + '" height="' + (y(base) - y(base + v)) + '" fill="' + s.cor + '" stroke="' + (s.contorno || '#fff') + '" stroke-width="1"/>';
            base += v;
          });
          if (o.totais) svg += '<text class="rotulo-valor" x="' + x(i) + '" y="' + (y(base) - 6) + '" text-anchor="middle">' + fmt(base) + '</text>';
        });
      } else {
        const k = o.series.length;
        const larg = grupo / k;
        o.rotulos.forEach((_, i) => {
          o.series.forEach((s, j) => {
            const v = s.valores[i];
            if (v === null || v === undefined) return;
            const bx = x(i) - grupo / 2 + j * larg;
            svg += '<rect x="' + (bx + 1) + '" y="' + y(v) + '" width="' + (larg - 2) + '" height="' + (y(o.min) - y(v)) + '" rx="3" fill="' + s.cor + '"' + (s.contorno ? ' stroke="' + s.contorno + '" stroke-width="1"' : '') + '/>';
          });
        });
      }
    } else {
      if (o.meta) {
        svg += '<line class="meta" x1="' + m.l + '" x2="' + (largura - m.r) + '" y1="' + y(o.meta.valor) + '" y2="' + y(o.meta.valor) + '"/>';
      }
      o.series.forEach(s => {
        const pontos = s.valores.map((v, i) => v === null ? null : [x(i), y(v)]).filter(Boolean);
        svg += '<polyline fill="none" stroke="' + s.cor + '" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"' + (s.tracejada ? ' stroke-dasharray="7 5"' : '') + ' points="' + pontos.map(p => p.join(',')).join(' ') + '"/>';
        pontos.forEach(p => { svg += '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="4" fill="#fff" stroke="' + s.cor + '" stroke-width="2.5"/>'; });
        const ult = s.valores.length - 1;
        if (o.valorFinal !== false && s.valores[ult] !== null) {
          svg += '<text class="rotulo-valor" x="' + (x(ult) + 10) + '" y="' + (y(s.valores[ult]) + 4) + '">' + fmt(s.valores[ult]) + unidade + '</text>';
        }
      });
    }
    svg += '</svg>';
    area.innerHTML = svg;
  }

  function grafico(el, o) {
    el.classList.add('grafico');
    el.innerHTML = legendaHtml(o) + '<div class="grafico-svg" role="img" aria-label="' + o.descricao.replace(/"/g, '&quot;') + '"></div>' + (o.semTabela ? '' : tabelaHtml(o));
    const registro = { el, o, area: el.querySelector('.grafico-svg'), largura: 0 };
    graficos.push(registro);
    desenhar(registro);
    return registro;
  }

  function renderizarGraficos(forcar) {
    graficos.forEach(r => { if (forcar) r.largura = 0; desenhar(r); });
  }

  let espera;
  window.addEventListener('resize', () => { clearTimeout(espera); espera = setTimeout(() => renderizarGraficos(), 120); });

  // ---------- Início ----------
  // Sem sessão válida, a página fica oculta enquanto o navegador redireciona.
  if (!protegerPagina()) document.documentElement.style.visibility = 'hidden';
  injetarIcones();
  montarCasca();
  montarPortal();
  iniciarAvisos();

  window.NC = {
    icone, grafico, renderizarGraficos, avisar, fmt, perfilAtual,
    verificarCredenciais, iniciarSessao, perfilDaConta: email => CONTAS_DEMO[String(email).trim().toLowerCase()],
    codigoValido: codigo => String(codigo).trim() === DEMO_CODIGO_2FA
  };

  document.addEventListener('DOMContentLoaded', () => {
    iniciarAbas();
    renderizarGraficos();
  });
})();
