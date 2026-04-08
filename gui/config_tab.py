"""
Compatibilidade retroativa.

Mantém o nome antigo de módulo que algumas versões anteriores do projeto
poderiam importar. A implementação real está em gui.tab_config.
"""

from gui.tab_config import ConfigTab

__all__ = ["ConfigTab"]
