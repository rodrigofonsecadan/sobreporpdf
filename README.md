# SobreporPDF

Ferramenta para sobreposição de arquivos PDF de projetos de engenharia com fundo branco transparente, similar ao recurso de Overlay do Bluebeam Revu.

## Funcionalidades

- **Sobreposição de PDFs**: Carregue múltiplos PDFs e sobreponha-os com fundo branco transparente
- **Colorização de camadas**: Cada camada pode ter uma cor diferente (preto, vermelho, azul, verde, laranja, roxo) para fácil identificação
- **Controle de opacidade**: Ajuste a opacidade individual de cada camada
- **Controle de visibilidade**: Ative/desative camadas individualmente
- **Navegação de páginas**: Navegue entre páginas de cada PDF
- **Zoom e Pan**: Zoom com roda do mouse e arraste para navegar
- **Limiar de transparência**: Ajuste fino do que é considerado "branco" para transparência
- **Exportação**: Exporte o resultado como PNG ou PDF
- **Múltiplos DPIs**: Renderize em 72, 100, 150, 200 ou 300 DPI

## Instalação

```bash
pip install -r requirements.txt
```

## Uso

```bash
python sobreporpdf.py
```

### Atalhos de teclado

| Atalho | Ação |
|--------|------|
| Ctrl+O | Adicionar PDF |
| Ctrl++ | Zoom in |
| Ctrl+- | Zoom out |
| Ctrl+0 | Zoom 100% |
| Ctrl+E | Exportar PNG |
| F5 | Processar sobreposição |

### Como usar

1. Clique em **Adicionar PDF** para carregar os PDFs que deseja sobrepor
2. A primeira camada fica em preto (original), a segunda em vermelho, a terceira em azul, etc.
3. Ajuste a **cor**, **opacidade** e **visibilidade** de cada camada no painel lateral
4. Use o **limiar de branco** para ajustar a sensibilidade da transparência (valores maiores = apenas pixels muito brancos ficam transparentes)
5. Exporte o resultado como PNG ou PDF

### Caso de uso típico

Comparar duas revisões de um projeto de engenharia:
1. Carregue a revisão antiga (ficará em preto)
2. Carregue a revisão nova (ficará em vermelho)
3. As diferenças entre as revisões ficam claramente visíveis pelas cores

## Dependências

- **PyMuPDF** (fitz) - Renderização de PDFs
- **Pillow** - Processamento de imagens
- **tkinter** - Interface gráfica (incluído no Python)
