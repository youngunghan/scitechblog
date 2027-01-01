import io
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
import matplotlib.patches as patches

def create_latex_thumbnail(output_path):
    # Setup figure
    fig, ax = plt.subplots(figsize=(10, 6), dpi=100)
    fig.patch.set_facecolor('#1e1e1e')
    ax.set_facecolor('#1e1e1e')
    
    # Remove axes
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    ax.axis('off')
    
    # Draw browser window-like container
    window = patches.FancyBboxPatch((5, 5), 90, 50,
                                   boxstyle="round,pad=0,rounding_size=1",
                                   facecolor='#252526',
                                   edgecolor='#333333',
                                   linewidth=1)
    ax.add_patch(window)
    
    # Window controls
    ax.add_patch(patches.Circle((10, 52), 0.8, color='#ff5f56'))
    ax.add_patch(patches.Circle((13, 52), 0.8, color='#ffbd2e'))
    ax.add_patch(patches.Circle((16, 52), 0.8, color='#27c93f'))
    
    # Content
    font_family = 'monospace'
    
    # Title
    ax.text(50, 45, "Math Rendering Issue", 
            color='#ffffff', fontsize=20, fontfamily=font_family,
            ha='center', weight='bold')
            
    # "Before" section: the literal source text (parse_math=False keeps the $ signs)
    ax.text(16.5, 36, "Before (Raw Text):", color='#ff5f56', fontsize=15, fontfamily=font_family)
    ax.text(16.5, 30, r"$O(N \log N)$", color='#cccccc', fontsize=16, fontfamily=font_family,
            parse_math=False)
    ax.text(16.5, 24.5, r"$\sum_{i=1}^{n} i$", color='#cccccc', fontsize=16, fontfamily=font_family,
            parse_math=False)
    
    # Arrow
    ax.arrow(48.5, 28, 5.5, 0, head_width=2, head_length=2, fc='#569cd6', ec='#569cd6')
    
    # "After" section: the same strings, typeset by Matplotlib's mathtext
    ax.text(57, 36, "After (typeset):", color='#4af626', fontsize=15, fontfamily=font_family)
    ax.text(62, 30.5, r"$O(N \log N)$", color='#ffffff', fontsize=17)
    ax.text(62, 23.5, r"$\sum_{i=1}^{n} i$", color='#ffffff', fontsize=17)

    # Config snippet
    box = patches.Rectangle((16.5, 7), 67, 11.5, facecolor='#1e1e1e', edgecolor='#333333')
    ax.add_patch(box)
    ax.text(19, 14.8, "---", color='#569cd6', fontsize=13, fontfamily=font_family)
    ax.text(19, 11.8, "math: true", color='#4af626', fontsize=13, fontfamily=font_family, weight='bold')
    ax.text(19, 8.8, "---", color='#569cd6', fontsize=13, fontfamily=font_family)

    # Save
    buffer = io.BytesIO()
    plt.savefig(buffer, format='png', bbox_inches='tight', pad_inches=0.1, facecolor='#1e1e1e',
                metadata={'Software': None})
    plt.close()
    buffer.seek(0)
    Image.open(buffer).convert('RGB').save(output_path, format='WEBP', quality=85, method=6)

if __name__ == "__main__":
    import os
    os.makedirs("assets/img/posts/troubleshooting", exist_ok=True)
    create_latex_thumbnail("assets/img/posts/troubleshooting/latex_thumbnail.webp")
    print("Thumbnail generated successfully.")
