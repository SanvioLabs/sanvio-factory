"""The loop on Azure Repos (SPEC-011 Goal 1): scripts/azure_devops.py and the loop's Azure DevOps host.

No test here reaches Azure DevOps. Each organisation, project and repository is invented."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import azure_devops  # noqa: E402 (needs scripts/ on the path first)


class AzureOrigin(unittest.TestCase):
    """T013: an Azure Repos origin read as organisation, project and repository; anything else isn't one."""

    def test_the_forms_azure_repos_gives(self):
        cases = {
            "https://dev.azure.com/fabrikam-example/Website/_git/web":
                ("fabrikam-example", "Website", "web"),
            "https://fabrikam-example@dev.azure.com/fabrikam-example/Website/_git/web":
                ("fabrikam-example", "Website", "web"),
            "https://dev.azure.com/fabrikam-example/Website/_git/web/":
                ("fabrikam-example", "Website", "web"),
            "HTTPS://Dev.Azure.Com/fabrikam-example/Website/_git/web":
                ("fabrikam-example", "Website", "web"),
            "git@ssh.dev.azure.com:v3/fabrikam-example/Website/web":
                ("fabrikam-example", "Website", "web"),
            "ssh://git@ssh.dev.azure.com/v3/fabrikam-example/Website/web":
                ("fabrikam-example", "Website", "web"),
            "https://fabrikam-example.visualstudio.com/Website/_git/web":
                ("fabrikam-example", "Website", "web"),
            "https://fabrikam-example.visualstudio.com/DefaultCollection/Website/_git/web":
                ("fabrikam-example", "Website", "web"),
            "fabrikam-example@vs-ssh.visualstudio.com:v3/fabrikam-example/Website/web":
                ("fabrikam-example", "Website", "web"),
            # A repository named as its project, which Azure Repos also serves under the organisation alone.
            "https://dev.azure.com/fabrikam-example/_git/Website":
                ("fabrikam-example", "Website", "Website"),
            # Spaces, as Azure DevOps writes them in a clone URL.
            "https://dev.azure.com/fabrikam-example/Fabrikam%20Fiber/_git/Fabrikam%20Web":
                ("fabrikam-example", "Fabrikam Fiber", "Fabrikam Web"),
            "git@ssh.dev.azure.com:v3/fabrikam-example/Fabrikam%20Fiber/Fabrikam%20Web":
                ("fabrikam-example", "Fabrikam Fiber", "Fabrikam Web"),
        }
        for url, want in cases.items():
            with self.subTest(url=url):
                got = azure_devops.repo_of(url)
                self.assertEqual(tuple(got), want)
                self.assertEqual((got.organisation, got.project, got.repository), want)

    def test_a_password_in_the_url_is_never_kept(self):
        got = azure_devops.repo_of("https://someone:s3cret-value@dev.azure.com/fabrikam-example/Website/_git/web")
        self.assertEqual(tuple(got), ("fabrikam-example", "Website", "web"))
        self.assertNotIn("s3cret", repr(got))

    def test_anything_else_is_not_azure_repos(self):
        for url in (
            "https://github.com/o/r.git",
            "git@github.com:o/r.git",
            "https://gitlab.com/o/r.git",
            "/tmp/origin.git",
            "",
            # Off Azure DevOps, or a lookalike host.
            "https://dev.azure.com.example.net/fabrikam-example/Website/_git/web",
            "https://evil.example/dev.azure.com/fabrikam-example/Website/_git/web",
            "https://notdev.azure.com/fabrikam-example/Website/_git/web",
            "https://fabrikam-example.visualstudio.com.example.net/Website/_git/web",
            "http://dev.azure.com/fabrikam-example/Website/_git/web",
            # Not a repository's URL.
            "https://dev.azure.com/fabrikam-example/Website",
            "https://dev.azure.com/fabrikam-example/Website/_git",
            "https://dev.azure.com/fabrikam-example/Website/_git/web/extra",
            "https://dev.azure.com/fabrikam-example/Website/_wiki/wikis/web",
            "git@ssh.dev.azure.com:v2/fabrikam-example/Website/web",
            "git@ssh.dev.azure.com:v3/fabrikam-example/Website",
            # Names that would reach another path once decoded, or that Azure DevOps refuses.
            "https://dev.azure.com/fabrikam-example/Website%2F..%2FOther/_git/web",
            "https://dev.azure.com/fabrikam-example/../Other/_git/web",
            "https://dev.azure.com/fabrikam-example/Website/_git/..",
            "https://dev.azure.com/fabrikam-example/Website/_git/%2e%2e",
            "https://dev.azure.com/fabrikam-example/Web%5Csite/_git/web",
            "https://dev.azure.com/fabrikam-example/Web%0Asite/_git/web",
            "https://dev.azure.com/fabrikam-example/Website/_git/web?x=1",
            "https://dev.azure.com/fabrikam-example/Website/_git/web#frag",
            "https://dev.azure.com/-bad-/Website/_git/web",
            "https://dev.azure.com/fab_rikam/Website/_git/web",
            "https://dev.azure.com/fabrikam-example/Website/_git/web%",
        ):
            with self.subTest(url=url):
                self.assertIsNone(azure_devops.repo_of(url))

    def test_a_value_that_isnt_a_string_is_not_azure_repos(self):
        for value in (None, 3, b"https://dev.azure.com/o/p/_git/r"):
            with self.subTest(value=value):
                self.assertIsNone(azure_devops.repo_of(value))


if __name__ == "__main__":
    unittest.main()
