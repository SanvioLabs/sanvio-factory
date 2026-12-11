"""Azure DevOps for the loop (SPEC-011 Goal 1): reading an Azure Repos origin.

Standard library only, as the rest of scripts/ is (NFR-002). Azure DevOps Services only, dev.azure.com and the
older <organisation>.visualstudio.com; Azure DevOps Server is out of scope (Q4).
"""

import collections
import re
from urllib.parse import unquote

AzureRepo = collections.namedtuple("AzureRepo", "organisation project repository")

# An organisation's name as Azure DevOps allows it: letters, digits and hyphens, a letter or digit at each end.
ORGANISATION = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,48}[A-Za-z0-9])?")
# The characters Azure DevOps refuses in a project's or repository's name, control characters, and a percent
# sign, which only a name decoded twice would carry.
REFUSED_IN_NAME = re.compile(r'[\x00-\x1f\x7f/\\:*?"<>|;#$%{},+=\[\]]')

# Each form a clone URL takes, matched whole and case-blind on the host. A path segment is anything but a slash,
# a query or a fragment, so neither can hide in one; its name is checked once decoded.
_SEGMENT = r"[^/?#\s]+"
FORMS = (
    re.compile(r"https://(?:[^@/?#\s]*@)?dev\.azure\.com/(?P<org>{0})/(?:(?P<project>{0})/)?_git/(?P<repo>{0})/?"
               .format(_SEGMENT), re.I),
    re.compile(r"https://(?:[^@/?#\s]*@)?(?P<org>[A-Za-z0-9-]+)\.visualstudio\.com/(?:DefaultCollection/)?"
               r"(?:(?P<project>{0})/)?_git/(?P<repo>{0})/?".format(_SEGMENT), re.I),
    re.compile(r"(?:ssh://)?git@ssh\.dev\.azure\.com[:/]v3/(?P<org>{0})/(?P<project>{0})/(?P<repo>{0})/?"
               .format(_SEGMENT), re.I),
    re.compile(r"(?:ssh://)?[^@/?#\s]+@vs-ssh\.visualstudio\.com[:/]v3/(?P<org>{0})/(?P<project>{0})/(?P<repo>{0})/?"
               .format(_SEGMENT), re.I),
)


def _name(raw):
    """A project's or repository's name, decoded once, or None where Azure DevOps wouldn't have it."""
    name = unquote(raw)
    # A leading dot refuses "." and ".." too.
    if not name or len(name) > 64 or name.startswith(("_", ".")) or name.endswith(".") \
            or REFUSED_IN_NAME.search(name):
        return None
    return name


def repo_of(url):
    """The AzureRepo an Azure Repos clone URL names, or None for any other URL. Any user or password in the URL
    is dropped: only the three names are kept."""
    if not isinstance(url, str):
        return None
    for form in FORMS:
        found = form.fullmatch(url)
        if not found:
            continue
        organisation = found.group("org")
        if not ORGANISATION.fullmatch(organisation):
            return None
        repository = _name(found.group("repo"))
        project = _name(found.group("project")) if found.group("project") else repository
        if repository is None or project is None:
            return None
        return AzureRepo(organisation, project, repository)
    return None
