"""
Suíte de testes do projeto (unittest padrão, sem dependências externas).

Organização espelhando os módulos do pacote media_para_texto: cada arquivo
test_<dominio>_<responsabilidade>.py cobre exatamente um módulo. Fixtures
compartilhadas (geração de mídia via FFmpeg) vivem em tests/suporte.py.

Execução, na raiz do projeto:
    python -m unittest discover -s tests -v
"""
