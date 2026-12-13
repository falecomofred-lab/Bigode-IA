# Modelos GGUF e llama.cpp

O catálogo deste clone está em `baixar_modelos_gguf.py`. A ferramenta valida cabeçalho/quantização GGUF e registra os hashes em `modelos/modelos_catalogo.json`. Há seis entradas: Llama 3.1 8B, Qwen2.5-Coder 7B, DeepSeek-R1-Distill-Qwen 7B, Gemma 2 9B, Moondream 2 e MiniCPM-V 2.6. Leia a licença de cada modelo antes de uso comercial. Llama e Gemma têm termos próprios; MiniCPM-V exige atenção à licença dos pesos.

## Preparar o runtime

O repositório oficial llama.cpp não publica binários anexados em todas as versões. Compile no Windows (Visual Studio Build Tools com workload C++ e CMake) em Developer PowerShell:

```powershell
git clone https://github.com/ggml-org/llama.cpp
cd llama.cpp
cmake -B build -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON
cmake --build build --config Release --target llama-server llama-quantize -j 4
```

Copie `build/bin/Release/llama-server.exe` (ou o caminho equivalente gerado pelo CMake) para a pasta `Cerebro`, e configure `LLAMA_QUANTIZE` para `llama-quantize.exe`. O gerenciador do Bigode procura `llama-server.exe` e `llamafile*.exe` nas pastas de modelos/projeto. Em Linux, use `cmake -B build -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DLLAMA_CURL=OFF` e os mesmos targets.

## Baixar os arquivos

```powershell
python -m pip install -r requirements-modelos.txt
python baixar_modelos_gguf.py --lista
$env:LLAMA_QUANTIZE = "C:\caminho\llama.cpp\build\bin\Release\llama-quantize.exe"
python baixar_modelos_gguf.py --modelos llama31 qwen25coder deepseekr1 gemma29b moondream2 minicpmv26 --yes
```

O conjunto ocupa aproximadamente 28–32 GB, dependendo da revisão, quantização Moondream e arquivos `mmproj`; tenha espaço e banda antes de iniciar. Os quatro modelos de texto são Q4_K_M. A origem pública verificada de Moondream oferece modelo F16 e `mmproj` F16 compatível, não um par pronto Q4; o script quantiza somente o modelo principal com `llama-quantize Q4_K_M` e conserva o projetor da mesma revisão. MiniCPM-V baixa o arquivo principal Q4_K_M e o `mmproj` F16 indicado no manifesto. O download retoma por arquivo; GGUF preexistente não é sobrescrito.

Para processar em etapas, passe os IDs desejados. Se baixar Moondream, forneça o quantizador. O arquivo principal Q4_K_M e o projetor devem ficar juntos em `Cerebro/modelos/`; não misture `mmproj` de versões/modelos diferentes.

## VLM local de imagem

Com Moondream e seu `mmproj` presentes, inicie o `llama-server` com `--mmproj` e `--alias moondream2`. O helper `../Pipi IA/iniciar_modelo_visao.py` faz isso em `127.0.0.1:8083` com o par do manifesto; por padrão usa CPU e contexto 4096. MiniCPM-V pode ser iniciado com `--model minicpmv26`. Não carregue `mmproj` isolado como modelo de chat.
