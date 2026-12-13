# Venure.com.br - Tecnologia
import ast
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "cerebro.py"


def load_policy():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                and n.name == "_confirmacao_manual_obrigatoria")
    namespace = {"Path": Path}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), "exec"), namespace)
    return namespace[node.name]


class ManualConfirmationTests(unittest.TestCase):
    def test_destructive_and_high_impact_tools_always_require_click(self):
        policy = load_policy()
        for name in ("mover", "apagar", "rodar_comando", "blender_executar",
                     "blender_executar_script", "blender_salvar",
                     "blender_renderizar_imagem", "github_criar_repo",
                     "github_commit", "github_issue"):
            with self.subTest(tool=name):
                self.assertTrue(policy(name, {}))

    def test_new_file_is_not_classified_as_overwrite_but_existing_file_is(self):
        policy = load_policy()
        with tempfile.TemporaryDirectory() as tmp:
            new_file = Path(tmp) / "new.md"
            existing_file = Path(tmp) / "existing.md"
            existing_file.write_text("original", encoding="utf-8")
            self.assertFalse(policy("escrever_arquivo", {"caminho": str(new_file)}))
            self.assertTrue(policy("escrever_arquivo", {"caminho": str(existing_file)}))

    def test_unrecognized_operations_do_not_get_false_positive(self):
        policy = load_policy()
        self.assertFalse(policy("blender_inspecionar_cena", {}))
        self.assertFalse(policy("blender_criar_primitiva", {}))


if __name__ == "__main__":
    unittest.main()
