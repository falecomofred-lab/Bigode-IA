#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import getpass
import json
import os
import sys
from pathlib import Path

# Carrega o módulo soul_wordpress existente
try:
    import soul_wordpress
except ImportError:
    sys.path.append(str(Path(__file__).resolve().parent))
    import soul_wordpress

print("=" * 68)
print(" CONEXÃO BIGODE IA  <->  PROJETO SOUL (WORDPRESS)")
print("=" * 68)
print()
print(" Site alvo configurado: https://projetosoul.com.br")
print()

usuario = input(" Digite seu Usuário do WordPress (ex: frederico) > ").strip()
if not usuario:
    print("\n [ERRO] O usuário é obrigatório.\n")
    sys.exit(1)

print()
print(" Digite a Senha de Aplicação gerada no WordPress.")
print(" (Por segurança, os caracteres NÃO aparecem ao digitar)")
senha = getpass.getpass(" Senha de Aplicação > ").strip()
if not senha:
    print("\n [ERRO] A senha de aplicação é obrigatória.\n")
    sys.exit(1)

print()
print(" [1/3] Salvando configuração com permissão restrita...")
dados = {
    "url": "https://projetosoul.com.br",
    "usuario": usuario,
    "app_password": senha,
    "ativo": True
}

try:
    resumo = soul_wordpress.salvar_config(dados)
    print("       Configuração gravada com sucesso em conexoes.json.")
except Exception as e:
    print(f" [ERRO] Falha ao gravar configuração: {e}")
    sys.exit(1)

print(" [2/3] Testando comunicação com https://projetosoul.com.br/wp-json/wp/v2...")
resultado = soul_wordpress.testar_conexao()

if resultado.get("ok"):
    print()
    print("=" * 68)
    print(" SUCESSO! BIGODE CONECTADO AO PROJETO SOUL!")
    print("=" * 68)
    print(f" Usuário autenticado : {resultado.get('usuario')}")
    cats = resultado.get("categorias") or []
    if cats:
        print(f" Categorias encontradas ({len(cats)}):")
        for c in cats[:8]:
            print(f"   • [{c.get('id')}] {c.get('nome')}")
        if len(cats) > 8:
            print(f"   ... e mais {len(cats) - 8} categorias.")
    print()
    print(" Agora o Bigode tem acesso direto para criar rascunhos de artigos,")
    print(" kits para redes sociais e carrosséis no Projeto Soul!")
    print("=" * 68)
else:
    print()
    print(" [FALHA NA CONEXÃO]")
    print(f" Detalhe: {resultado.get('mensagem')}")
    print(" Confira se o usuário e a Senha de Aplicação foram digitados corretamente.")
    print("=" * 68)
