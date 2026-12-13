@echo off
echo COMANDO: "G:\Outros computadores\USB e dispositivos externos\Pen IA\llamafile-0.10.3.exe.exe" -m "C:\Bigode-Modelos\qwen-image-2.1-UC-Q4_K_M.gguf" --server --port 8082 --gpu disable -c 32768 -t 8 -tb 16 -b 2048 -ub 512 --parallel 1 --no-warmup --cache-ram 6144 > "C:\projetos\Bigode 2\Cerebro\motor.log"
echo. >> "C:\projetos\Bigode 2\Cerebro\motor.log"
"G:\Outros computadores\USB e dispositivos externos\Pen IA\llamafile-0.10.3.exe.exe" -m "C:\Bigode-Modelos\qwen-image-2.1-UC-Q4_K_M.gguf" --server --port 8082 --gpu disable -c 32768 -t 8 -tb 16 -b 2048 -ub 512 --parallel 1 --no-warmup --cache-ram 6144 >> "C:\projetos\Bigode 2\Cerebro\motor.log" 2>&1
