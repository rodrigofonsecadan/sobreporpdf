"""
SobreporPDF - Sobreposição de PDFs de Engenharia
Ferramenta para sobrepor arquivos PDF com fundo branco transparente,
similar ao Bluebeam Revu Overlay.
"""

import tkinter as tk
from tkinter import filedialog, ttk, messagebox
from PIL import Image, ImageTk
import fitz  # PyMuPDF
import io
import os
import threading


# Cores padrão para colorir cada camada (RGBA)
CORES_CAMADAS = [
    (0, 0, 0, 255),        # Preto (original) - camada 1
    (255, 0, 0, 255),      # Vermelho - camada 2
    (0, 0, 255, 255),      # Azul - camada 3
    (0, 128, 0, 255),      # Verde - camada 4
    (255, 140, 0, 255),    # Laranja - camada 5
    (128, 0, 128, 255),    # Roxo - camada 6
]

NOMES_CORES = ["Preto", "Vermelho", "Azul", "Verde", "Laranja", "Roxo"]


def renderizar_pagina_pdf(caminho_pdf, num_pagina=0, dpi=150):
    """Renderiza uma página do PDF como imagem PIL."""
    doc = fitz.open(caminho_pdf)
    if num_pagina >= len(doc):
        num_pagina = 0
    pagina = doc[num_pagina]
    zoom = dpi / 72.0
    matriz = fitz.Matrix(zoom, zoom)
    pix = pagina.get_pixmap(matrix=matriz, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    total_paginas = len(doc)
    doc.close()
    return img, total_paginas


def tornar_branco_transparente(img, limiar=240):
    """
    Torna pixels brancos (ou quase brancos) transparentes.
    O limiar define o quão 'branco' um pixel precisa ser para ficar transparente.
    Quanto maior o limiar, mais restrito (apenas pixels muito brancos ficam transparentes).
    """
    img_rgba = img.convert("RGBA")
    dados = img_rgba.getdata()

    novos_dados = []
    for r, g, b, a in dados:
        if r >= limiar and g >= limiar and b >= limiar:
            novos_dados.append((r, g, b, 0))  # Transparente
        else:
            novos_dados.append((r, g, b, a))

    img_rgba.putdata(novos_dados)
    return img_rgba


def colorir_conteudo(img_rgba, cor):
    """
    Recolore o conteúdo não-transparente de uma imagem para a cor especificada.
    Pixels escuros ficam com a cor escolhida, mantendo a intensidade original.
    """
    if cor == (0, 0, 0, 255):
        return img_rgba  # Preto = manter original

    dados = img_rgba.getdata()
    novos_dados = []
    cr, cg, cb, _ = cor

    for r, g, b, a in dados:
        if a == 0:
            novos_dados.append((r, g, b, 0))
        else:
            # Calcular intensidade (quão escuro é o pixel)
            intensidade = 1.0 - (r + g + b) / (3 * 255.0)
            nr = int(cr * intensidade + 255 * (1 - intensidade))
            ng = int(cg * intensidade + 255 * (1 - intensidade))
            nb = int(cb * intensidade + 255 * (1 - intensidade))
            novos_dados.append((nr, ng, nb, a))

    img_rgba.putdata(novos_dados)
    return img_rgba


def sobrepor_imagens(imagens):
    """
    Sobrepõe uma lista de imagens RGBA, na ordem fornecida.
    A primeira imagem é a base.
    """
    if not imagens:
        return None

    # Encontrar o maior tamanho
    largura_max = max(img.width for img in imagens)
    altura_max = max(img.height for img in imagens)

    # Criar imagem base branca
    resultado = Image.new("RGBA", (largura_max, altura_max), (255, 255, 255, 255))

    for img in imagens:
        # Centralizar se necessário
        x = (largura_max - img.width) // 2
        y = (altura_max - img.height) // 2
        resultado.paste(img, (x, y), img)

    return resultado


class CamadaPDF:
    """Representa uma camada de PDF carregada."""

    def __init__(self, caminho, cor_idx=0):
        self.caminho = caminho
        self.nome = os.path.basename(caminho)
        self.cor_idx = cor_idx
        self.visivel = True
        self.pagina_atual = 0
        self.total_paginas = 0
        self.opacidade = 100  # percentual


class AplicacaoSobreporPDF:
    """Aplicação principal com interface gráfica."""

    def __init__(self, root):
        self.root = root
        self.root.title("SobreporPDF - Sobreposição de PDFs de Engenharia")
        self.root.geometry("1200x800")
        self.root.minsize(900, 600)

        self.camadas = []
        self.imagem_resultado = None
        self.imagem_tk = None
        self.dpi = 150
        self.limiar_branco = 240
        self.zoom_nivel = 1.0

        # Variáveis de pan (arrastar)
        self.pan_x = 0
        self.pan_y = 0
        self.arrastando = False
        self.arrasto_inicio_x = 0
        self.arrasto_inicio_y = 0

        self._criar_interface()
        self._criar_atalhos()

    def _criar_interface(self):
        """Cria todos os widgets da interface."""
        # Frame principal dividido em painel lateral e área de visualização
        self.frame_principal = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        self.frame_principal.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # === Painel lateral esquerdo ===
        self.frame_lateral = ttk.Frame(self.frame_principal, width=320)
        self.frame_principal.add(self.frame_lateral, weight=0)

        # Botões de ação
        frame_botoes = ttk.LabelFrame(self.frame_lateral, text="Arquivos PDF", padding=5)
        frame_botoes.pack(fill=tk.X, padx=5, pady=5)

        ttk.Button(frame_botoes, text="Adicionar PDF",
                   command=self._adicionar_pdf).pack(fill=tk.X, pady=2)
        ttk.Button(frame_botoes, text="Remover Selecionado",
                   command=self._remover_camada).pack(fill=tk.X, pady=2)
        ttk.Button(frame_botoes, text="Limpar Tudo",
                   command=self._limpar_tudo).pack(fill=tk.X, pady=2)

        # Lista de camadas
        frame_camadas = ttk.LabelFrame(self.frame_lateral, text="Camadas", padding=5)
        frame_camadas.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.lista_camadas = tk.Listbox(frame_camadas, selectmode=tk.SINGLE,
                                         height=8, font=("Consolas", 10))
        self.lista_camadas.pack(fill=tk.BOTH, expand=True, pady=2)
        self.lista_camadas.bind("<<ListboxSelect>>", self._ao_selecionar_camada)

        # Controles da camada selecionada
        frame_ctrl = ttk.LabelFrame(self.frame_lateral, text="Controles da Camada", padding=5)
        frame_ctrl.pack(fill=tk.X, padx=5, pady=5)

        # Visibilidade
        self.var_visivel = tk.BooleanVar(value=True)
        ttk.Checkbutton(frame_ctrl, text="Visível",
                        variable=self.var_visivel,
                        command=self._alterar_visibilidade).pack(anchor=tk.W)

        # Cor
        frame_cor = ttk.Frame(frame_ctrl)
        frame_cor.pack(fill=tk.X, pady=2)
        ttk.Label(frame_cor, text="Cor:").pack(side=tk.LEFT)
        self.combo_cor = ttk.Combobox(frame_cor, values=NOMES_CORES,
                                       state="readonly", width=12)
        self.combo_cor.pack(side=tk.LEFT, padx=5)
        self.combo_cor.bind("<<ComboboxSelected>>", self._alterar_cor)

        # Opacidade
        frame_opac = ttk.Frame(frame_ctrl)
        frame_opac.pack(fill=tk.X, pady=2)
        ttk.Label(frame_opac, text="Opacidade:").pack(side=tk.LEFT)
        self.var_opacidade = tk.IntVar(value=100)
        self.scale_opacidade = ttk.Scale(frame_opac, from_=10, to=100,
                                          variable=self.var_opacidade,
                                          orient=tk.HORIZONTAL,
                                          command=self._alterar_opacidade)
        self.scale_opacidade.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.label_opacidade = ttk.Label(frame_opac, text="100%", width=5)
        self.label_opacidade.pack(side=tk.LEFT)

        # Página
        frame_pag = ttk.Frame(frame_ctrl)
        frame_pag.pack(fill=tk.X, pady=2)
        ttk.Button(frame_pag, text="<", width=3,
                   command=self._pagina_anterior).pack(side=tk.LEFT)
        self.label_pagina = ttk.Label(frame_pag, text="Página: -")
        self.label_pagina.pack(side=tk.LEFT, padx=10)
        ttk.Button(frame_pag, text=">", width=3,
                   command=self._proxima_pagina).pack(side=tk.LEFT)

        # Configurações
        frame_config = ttk.LabelFrame(self.frame_lateral, text="Configurações", padding=5)
        frame_config.pack(fill=tk.X, padx=5, pady=5)

        # DPI
        frame_dpi = ttk.Frame(frame_config)
        frame_dpi.pack(fill=tk.X, pady=2)
        ttk.Label(frame_dpi, text="DPI:").pack(side=tk.LEFT)
        self.var_dpi = tk.IntVar(value=150)
        combo_dpi = ttk.Combobox(frame_dpi, textvariable=self.var_dpi,
                                  values=[72, 100, 150, 200, 300],
                                  state="readonly", width=6)
        combo_dpi.pack(side=tk.LEFT, padx=5)
        combo_dpi.bind("<<ComboboxSelected>>", self._alterar_dpi)

        # Limiar de branco
        frame_limiar = ttk.Frame(frame_config)
        frame_limiar.pack(fill=tk.X, pady=2)
        ttk.Label(frame_limiar, text="Limiar branco:").pack(side=tk.LEFT)
        self.var_limiar = tk.IntVar(value=240)
        self.scale_limiar = ttk.Scale(frame_limiar, from_=200, to=255,
                                       variable=self.var_limiar,
                                       orient=tk.HORIZONTAL,
                                       command=self._alterar_limiar)
        self.scale_limiar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.label_limiar = ttk.Label(frame_limiar, text="240", width=4)
        self.label_limiar.pack(side=tk.LEFT)

        # Botão de processar e exportar
        frame_acoes = ttk.Frame(self.frame_lateral)
        frame_acoes.pack(fill=tk.X, padx=5, pady=5)

        ttk.Button(frame_acoes, text="Processar Sobreposição",
                   command=self._processar).pack(fill=tk.X, pady=2)
        ttk.Button(frame_acoes, text="Exportar PNG",
                   command=self._exportar_png).pack(fill=tk.X, pady=2)
        ttk.Button(frame_acoes, text="Exportar PDF",
                   command=self._exportar_pdf).pack(fill=tk.X, pady=2)

        # === Área de visualização ===
        frame_vis = ttk.Frame(self.frame_principal)
        self.frame_principal.add(frame_vis, weight=1)

        # Toolbar de zoom
        frame_zoom = ttk.Frame(frame_vis)
        frame_zoom.pack(fill=tk.X, pady=2)
        ttk.Button(frame_zoom, text="Zoom -", command=self._zoom_menos).pack(side=tk.LEFT, padx=2)
        self.label_zoom = ttk.Label(frame_zoom, text="100%")
        self.label_zoom.pack(side=tk.LEFT, padx=5)
        ttk.Button(frame_zoom, text="Zoom +", command=self._zoom_mais).pack(side=tk.LEFT, padx=2)
        ttk.Button(frame_zoom, text="Ajustar", command=self._zoom_ajustar).pack(side=tk.LEFT, padx=2)
        ttk.Button(frame_zoom, text="100%", command=self._zoom_100).pack(side=tk.LEFT, padx=2)

        # Barra de status
        self.label_status = ttk.Label(frame_zoom, text="", foreground="gray")
        self.label_status.pack(side=tk.RIGHT, padx=10)

        # Canvas de visualização com scrollbars
        frame_canvas = ttk.Frame(frame_vis)
        frame_canvas.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(frame_canvas, bg="#808080", cursor="hand2")
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # Eventos de mouse para pan e zoom
        self.canvas.bind("<ButtonPress-1>", self._inicio_arrasto)
        self.canvas.bind("<B1-Motion>", self._arrastar)
        self.canvas.bind("<ButtonRelease-1>", self._fim_arrasto)
        self.canvas.bind("<MouseWheel>", self._zoom_roda)
        self.canvas.bind("<Button-4>", self._zoom_roda)  # Linux scroll up
        self.canvas.bind("<Button-5>", self._zoom_roda)  # Linux scroll down

    def _criar_atalhos(self):
        """Configura atalhos de teclado."""
        self.root.bind("<Control-o>", lambda e: self._adicionar_pdf())
        self.root.bind("<Control-plus>", lambda e: self._zoom_mais())
        self.root.bind("<Control-minus>", lambda e: self._zoom_menos())
        self.root.bind("<Control-0>", lambda e: self._zoom_100())
        self.root.bind("<Control-e>", lambda e: self._exportar_png())
        self.root.bind("<F5>", lambda e: self._processar())

    def _adicionar_pdf(self):
        """Abre diálogo para adicionar um arquivo PDF."""
        caminhos = filedialog.askopenfilenames(
            title="Selecionar PDFs",
            filetypes=[("Arquivos PDF", "*.pdf"), ("Todos", "*.*")]
        )
        if not caminhos:
            return

        for caminho in caminhos:
            cor_idx = len(self.camadas) % len(CORES_CAMADAS)
            camada = CamadaPDF(caminho, cor_idx)
            # Obter total de páginas
            try:
                _, total = renderizar_pagina_pdf(caminho, 0, 72)
                camada.total_paginas = total
            except Exception as e:
                messagebox.showerror("Erro", f"Erro ao abrir {caminho}:\n{e}")
                continue
            self.camadas.append(camada)

        self._atualizar_lista_camadas()
        if self.camadas:
            self.lista_camadas.selection_set(len(self.camadas) - 1)
            self._ao_selecionar_camada(None)
            self._processar()

    def _remover_camada(self):
        """Remove a camada selecionada."""
        sel = self.lista_camadas.curselection()
        if not sel:
            return
        idx = sel[0]
        self.camadas.pop(idx)
        self._atualizar_lista_camadas()
        if self.camadas:
            self._processar()
        else:
            self.canvas.delete("all")

    def _limpar_tudo(self):
        """Remove todas as camadas."""
        self.camadas.clear()
        self._atualizar_lista_camadas()
        self.canvas.delete("all")
        self.imagem_resultado = None

    def _atualizar_lista_camadas(self):
        """Atualiza a lista visual de camadas."""
        self.lista_camadas.delete(0, tk.END)
        for i, camada in enumerate(self.camadas):
            vis = "●" if camada.visivel else "○"
            cor = NOMES_CORES[camada.cor_idx]
            self.lista_camadas.insert(tk.END,
                                       f"{vis} [{cor}] {camada.nome}")

    def _ao_selecionar_camada(self, event):
        """Atualiza os controles quando uma camada é selecionada."""
        sel = self.lista_camadas.curselection()
        if not sel:
            return
        camada = self.camadas[sel[0]]
        self.var_visivel.set(camada.visivel)
        self.combo_cor.set(NOMES_CORES[camada.cor_idx])
        self.var_opacidade.set(camada.opacidade)
        self.label_opacidade.config(text=f"{camada.opacidade}%")
        self.label_pagina.config(
            text=f"Página: {camada.pagina_atual + 1}/{camada.total_paginas}")

    def _alterar_visibilidade(self):
        sel = self.lista_camadas.curselection()
        if not sel:
            return
        self.camadas[sel[0]].visivel = self.var_visivel.get()
        self._atualizar_lista_camadas()
        self.lista_camadas.selection_set(sel[0])
        self._processar()

    def _alterar_cor(self, event):
        sel = self.lista_camadas.curselection()
        if not sel:
            return
        nome_cor = self.combo_cor.get()
        idx_cor = NOMES_CORES.index(nome_cor)
        self.camadas[sel[0]].cor_idx = idx_cor
        self._atualizar_lista_camadas()
        self.lista_camadas.selection_set(sel[0])
        self._processar()

    def _alterar_opacidade(self, val):
        sel = self.lista_camadas.curselection()
        if not sel:
            return
        opac = int(float(val))
        self.camadas[sel[0]].opacidade = opac
        self.label_opacidade.config(text=f"{opac}%")

    def _alterar_dpi(self, event):
        self.dpi = self.var_dpi.get()

    def _alterar_limiar(self, val):
        self.limiar_branco = int(float(val))
        self.label_limiar.config(text=str(self.limiar_branco))

    def _pagina_anterior(self):
        sel = self.lista_camadas.curselection()
        if not sel:
            return
        camada = self.camadas[sel[0]]
        if camada.pagina_atual > 0:
            camada.pagina_atual -= 1
            self.label_pagina.config(
                text=f"Página: {camada.pagina_atual + 1}/{camada.total_paginas}")
            self._processar()

    def _proxima_pagina(self):
        sel = self.lista_camadas.curselection()
        if not sel:
            return
        camada = self.camadas[sel[0]]
        if camada.pagina_atual < camada.total_paginas - 1:
            camada.pagina_atual += 1
            self.label_pagina.config(
                text=f"Página: {camada.pagina_atual + 1}/{camada.total_paginas}")
            self._processar()

    def _processar(self):
        """Processa a sobreposição de todas as camadas visíveis."""
        if not self.camadas:
            return

        self.label_status.config(text="Processando...")
        self.root.update_idletasks()

        def _trabalho():
            try:
                imagens_processadas = []

                for camada in self.camadas:
                    if not camada.visivel:
                        continue

                    # Renderizar página
                    img, _ = renderizar_pagina_pdf(
                        camada.caminho, camada.pagina_atual, self.dpi)

                    # Tornar branco transparente
                    img_rgba = tornar_branco_transparente(img, self.limiar_branco)

                    # Aplicar cor da camada
                    cor = CORES_CAMADAS[camada.cor_idx]
                    img_rgba = colorir_conteudo(img_rgba, cor)

                    # Aplicar opacidade
                    if camada.opacidade < 100:
                        fator = camada.opacidade / 100.0
                        dados = img_rgba.getdata()
                        novos = [(r, g, b, int(a * fator)) for r, g, b, a in dados]
                        img_rgba.putdata(novos)

                    imagens_processadas.append(img_rgba)

                if imagens_processadas:
                    self.imagem_resultado = sobrepor_imagens(imagens_processadas)
                    self.root.after(0, self._exibir_resultado)
                else:
                    self.root.after(0,
                                    lambda: self.label_status.config(
                                        text="Nenhuma camada visível"))

            except Exception as e:
                self.root.after(0,
                                lambda: messagebox.showerror("Erro", str(e)))
                self.root.after(0,
                                lambda: self.label_status.config(text="Erro"))

        thread = threading.Thread(target=_trabalho, daemon=True)
        thread.start()

    def _exibir_resultado(self):
        """Exibe a imagem resultado no canvas."""
        if self.imagem_resultado is None:
            return

        # Aplicar zoom
        img = self.imagem_resultado
        if self.zoom_nivel != 1.0:
            novo_w = int(img.width * self.zoom_nivel)
            novo_h = int(img.height * self.zoom_nivel)
            if novo_w > 0 and novo_h > 0:
                img = img.resize((novo_w, novo_h), Image.LANCZOS)

        # Converter para formato Tk (sem transparência para exibição)
        img_exibir = Image.new("RGB", img.size, (128, 128, 128))
        img_exibir.paste(img, mask=img.split()[3] if img.mode == "RGBA" else None)

        self.imagem_tk = ImageTk.PhotoImage(img_exibir)

        self.canvas.delete("all")
        self.canvas.create_image(
            self.pan_x + img_exibir.width // 2,
            self.pan_y + img_exibir.height // 2,
            image=self.imagem_tk
        )
        self.canvas.config(scrollregion=(0, 0, img_exibir.width, img_exibir.height))

        self.label_status.config(
            text=f"{self.imagem_resultado.width}x{self.imagem_resultado.height}px | "
                 f"{len([c for c in self.camadas if c.visivel])} camada(s)")

    def _zoom_mais(self):
        self.zoom_nivel = min(self.zoom_nivel * 1.25, 5.0)
        self.label_zoom.config(text=f"{int(self.zoom_nivel * 100)}%")
        self._exibir_resultado()

    def _zoom_menos(self):
        self.zoom_nivel = max(self.zoom_nivel / 1.25, 0.1)
        self.label_zoom.config(text=f"{int(self.zoom_nivel * 100)}%")
        self._exibir_resultado()

    def _zoom_100(self):
        self.zoom_nivel = 1.0
        self.pan_x = 0
        self.pan_y = 0
        self.label_zoom.config(text="100%")
        self._exibir_resultado()

    def _zoom_ajustar(self):
        """Ajusta o zoom para caber na tela."""
        if self.imagem_resultado is None:
            return
        canvas_w = self.canvas.winfo_width()
        canvas_h = self.canvas.winfo_height()
        img_w = self.imagem_resultado.width
        img_h = self.imagem_resultado.height
        if img_w == 0 or img_h == 0:
            return
        self.zoom_nivel = min(canvas_w / img_w, canvas_h / img_h)
        self.pan_x = 0
        self.pan_y = 0
        self.label_zoom.config(text=f"{int(self.zoom_nivel * 100)}%")
        self._exibir_resultado()

    def _zoom_roda(self, event):
        """Zoom com roda do mouse."""
        if event.num == 4 or (hasattr(event, 'delta') and event.delta > 0):
            self._zoom_mais()
        elif event.num == 5 or (hasattr(event, 'delta') and event.delta < 0):
            self._zoom_menos()

    def _inicio_arrasto(self, event):
        self.arrastando = True
        self.arrasto_inicio_x = event.x
        self.arrasto_inicio_y = event.y

    def _arrastar(self, event):
        if self.arrastando:
            dx = event.x - self.arrasto_inicio_x
            dy = event.y - self.arrasto_inicio_y
            self.pan_x += dx
            self.pan_y += dy
            self.arrasto_inicio_x = event.x
            self.arrasto_inicio_y = event.y
            self._exibir_resultado()

    def _fim_arrasto(self, event):
        self.arrastando = False

    def _exportar_png(self):
        """Exporta o resultado como PNG."""
        if self.imagem_resultado is None:
            messagebox.showwarning("Aviso", "Processe a sobreposição primeiro.")
            return

        caminho = filedialog.asksaveasfilename(
            title="Exportar PNG",
            defaultextension=".png",
            filetypes=[("PNG", "*.png")]
        )
        if caminho:
            # Salvar com fundo branco
            img_final = Image.new("RGB", self.imagem_resultado.size, (255, 255, 255))
            img_final.paste(self.imagem_resultado,
                           mask=self.imagem_resultado.split()[3])
            img_final.save(caminho, "PNG", dpi=(self.dpi, self.dpi))
            self.label_status.config(text=f"Exportado: {os.path.basename(caminho)}")

    def _exportar_pdf(self):
        """Exporta o resultado como PDF."""
        if self.imagem_resultado is None:
            messagebox.showwarning("Aviso", "Processe a sobreposição primeiro.")
            return

        caminho = filedialog.asksaveasfilename(
            title="Exportar PDF",
            defaultextension=".pdf",
            filetypes=[("PDF", "*.pdf")]
        )
        if caminho:
            # Converter para RGB com fundo branco
            img_final = Image.new("RGB", self.imagem_resultado.size, (255, 255, 255))
            img_final.paste(self.imagem_resultado,
                           mask=self.imagem_resultado.split()[3])

            # Salvar como PDF
            img_final.save(caminho, "PDF", resolution=self.dpi)
            self.label_status.config(text=f"Exportado: {os.path.basename(caminho)}")


def main():
    root = tk.Tk()
    app = AplicacaoSobreporPDF(root)
    root.mainloop()


if __name__ == "__main__":
    main()
