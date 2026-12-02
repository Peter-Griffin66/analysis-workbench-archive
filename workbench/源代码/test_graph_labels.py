from app_paths import ROOT as APP_ROOT
import os, gc, unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from demo_app import QApplication, Main, Node


class GraphLabelRegression(unittest.TestCase):
    def test_people_remain_labeled_after_scene_population(self):
        app = QApplication.instance() or QApplication([])
        w = Main()
        gc.collect()
        app.processEvents()
        nodes = [n for n in w.graph.scene().items() if isinstance(n, Node)]
        self.assertGreater(len(nodes), 0)
        for node in nodes:
            text = [child.toPlainText() for child in node.childItems() if hasattr(child, "toPlainText")]
            self.assertIn(node.name, text, "Graph lost the visible person label: " + node.name)
        w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
