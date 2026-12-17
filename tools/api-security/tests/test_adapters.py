"""SPEC-034 REQ-012, AC-006, SEC-004: declared routes against deployed routes, both adapters."""
import unittest
from pathlib import Path

import _path  # noqa: F401  (imported for its sys.path side effect)
import fixture

from api_security.adapters import AdapterError, terraform_apigw


class TerraformAdapterTests(unittest.TestCase):
    def test_reads_literal_route_keys(self):
        root = fixture.project()
        got = terraform_apigw.deployed_routes(root, ["infra"])
        self.assertEqual(got, {("GET", "/v1/health"), ("GET", "/v1/records/{user_id}")})

    def test_an_interpolated_route_key_fails_closed(self):
        tf = 'resource "aws_apigatewayv2_route" "r" {\n  route_key = "GET ${var.prefix}/x"\n}\n'
        root = fixture.project(terraform=tf)
        with self.assertRaises(AdapterError):
            terraform_apigw.deployed_routes(root, ["infra"])

    def test_a_computed_route_key_fails_closed(self):
        tf = 'resource "aws_apigatewayv2_route" "r" {\n  for_each  = local.routes\n  route_key = each.key\n}\n'
        root = fixture.project(terraform=tf)
        with self.assertRaises(AdapterError):
            terraform_apigw.deployed_routes(root, ["infra"])

    def test_a_catch_all_route_fails_closed(self):
        tf = 'resource "aws_apigatewayv2_route" "r" {\n  route_key = "$default"\n}\n'
        root = fixture.project(terraform=tf)
        with self.assertRaises(AdapterError):
            terraform_apigw.deployed_routes(root, ["infra"])

    def test_a_missing_directory_fails_closed(self):
        root = fixture.project()
        with self.assertRaises(AdapterError):
            terraform_apigw.deployed_routes(root, ["no-such-dir"])


class CheckAgainstDeployedTests(unittest.TestCase):
    def test_matching_routes_pass(self):
        r = fixture.run_check(fixture.project())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_deployed_route_with_no_handler_fails(self):
        tf = fixture.TERRAFORM + 'resource "aws_apigatewayv2_route" "old" {\n  route_key = "POST /v1/voice/twiml"\n}\n'
        r = fixture.run_check(fixture.project(terraform=tf))
        self.assertEqual(r.returncode, 1)
        self.assertIn("POST /v1/voice/twiml", r.stdout)
        self.assertIn("deployed with no declared handler", r.stdout)

    def test_a_greedy_route_with_no_handler_points_at_the_dispatch_adapter(self):
        tf = fixture.TERRAFORM + 'resource "aws_apigatewayv2_route" "p" {\n  route_key = "ANY /{proxy+}"\n}\n'
        r = fixture.run_check(fixture.project(terraform=tf))
        self.assertEqual(r.returncode, 1)
        self.assertIn("dispatch", r.stdout)

    def test_a_handler_with_no_deployed_route_fails(self):
        tf = fixture.TERRAFORM.split('resource "aws_apigatewayv2_route" "records"')[0]
        r = fixture.run_check(fixture.project(terraform=tf))
        self.assertEqual(r.returncode, 1)
        self.assertIn("GET /v1/records/{user_id}", r.stdout)
        self.assertIn("declared with no deployed route", r.stdout)

    def test_an_undeclared_handler_fails(self):
        handlers = fixture.HANDLERS + '''
@router.route("POST /v1/forgotten")
def forgotten(event, identity):
    return {"statusCode": 200}
'''
        tf = fixture.TERRAFORM + 'resource "aws_apigatewayv2_route" "f" {\n  route_key = "POST /v1/forgotten"\n}\n'
        r = fixture.run_check(fixture.project(handlers=handlers, terraform=tf))
        self.assertEqual(r.returncode, 1)
        self.assertIn("POST /v1/forgotten", r.stdout)
        self.assertIn("no declaration", r.stdout)

    def test_dispatch_adapter_reads_the_router_and_refuses_a_plain_table(self):
        # review-spec, 2026-11-06 (T036): a plain table cannot show requests go through Router.handle.
        ok = fixture.run_check(fixture.project(adapter={"kind": "dispatch", "table": "app.handlers:router"}))
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        table = 'ROUTES = {"GET /v1/health": None, "GET /v1/records/{user_id}": None}\n'
        plain = fixture.run_check(fixture.project(adapter={"kind": "dispatch", "table": "app.table:ROUTES"},
                                                  extra={"app/table.py": table}))
        self.assertEqual(plain.returncode, 2, plain.stdout)
        self.assertIn("Router", plain.stdout)

    def test_dispatch_adapter_finds_a_route_declared_on_another_router(self):
        other = ("from api_security import Router, role\nrouter = Router()\n"
                 "@router.route('DELETE /v1/x')\n@role('user')\ndef x(event, identity):\n    return {}\n")
        r = fixture.run_check(fixture.project(adapter={"kind": "dispatch", "table": "app.handlers:router"},
                                              extra={"app/other.py": other},
                                              handler_modules=["app.handlers", "app.other"]))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("DELETE /v1/x: declared with no deployed route", r.stdout)

    def test_a_broken_config_is_an_error_not_a_pass(self):
        root = fixture.project()
        (root / "security" / "config.json").write_text("{not json", encoding="utf-8")
        r = fixture.run_check(root)
        self.assertNotEqual(r.returncode, 0)

    def test_a_handler_module_that_fails_to_import_is_an_error(self):
        r = fixture.run_check(fixture.project(handlers="raise RuntimeError('boom')\n"))
        self.assertNotEqual(r.returncode, 0)

# review-spec, 2026-11-06 (T036): Terraform the adapter cannot read is a failure, never a skip.
class TerraformUnreadableTests(unittest.TestCase):
    def assertRefused(self, terraform=fixture.TERRAFORM, extra=None, needle=None):
        root = fixture.project(terraform=terraform, extra=extra)
        with self.assertRaises(AdapterError) as ctx:
            terraform_apigw.deployed_routes(root, ["infra"])
        if needle:
            self.assertIn(needle, str(ctx.exception))

    def test_json_terraform(self):
        self.assertRefused(extra={"infra/routes.tf.json": "{}"}, needle="tf.json")

    def test_a_route_key_that_is_not_on_its_own_line(self):
        tf = fixture.TERRAFORM + 'resource "aws_apigatewayv2_route" "x" { route_key = "GET /v1/x" }\n'
        self.assertRefused(terraform=tf, needle="route_key")

    def test_a_function_url_rest_api_or_openapi_body(self):
        for tf in ('resource "aws_lambda_function_url" "u" {\n  authorization_type = "NONE"\n}\n',
                   'resource "aws_api_gateway_method" "m" {\n  http_method = "GET"\n}\n',
                   'resource "aws_apigatewayv2_api" "api" {\n  name = "x"\n  body = file("openapi.json")\n}\n',
                   'resource "aws_apigatewayv2_api" "api" {\n  name = "x"\n  target = aws_lambda_function.f.arn\n}\n'):
            with self.subTest(tf=tf.split(chr(10))[0]):
                self.assertRefused(terraform=fixture.TERRAFORM + tf)

    def test_a_route_outside_the_configured_paths(self):
        extra = {"modules/api/routes.tf": 'resource "aws_apigatewayv2_route" "x" {\n  route_key = "GET /v1/x"\n}\n'}
        self.assertRefused(extra=extra, needle="modules/api/routes.tf")

    # Security re-review, 2026-11-06: braces in strings, comments and heredocs; labels; other files.

    def test_body_or_target_hidden_behind_a_brace_is_still_seen(self):
        api = lambda inner: 'resource "aws_apigatewayv2_api" "x" {\n  name = "x"\n' + inner + '\n}\n'
        for inner in ('  description = "}"\n  body = file("o.json")',
                      '  # }\n  body = file("o.json")',
                      '  description = <<EOT\n}\nEOT\n  body = file("o.json")',
                      '  /* } */\n  body = file("o.json")',
                      '  tags = { a = "}" }\n  target = aws_lambda_function.f.arn'):
            with self.subTest(inner=inner):
                self.assertRefused(terraform=fixture.TERRAFORM + api(inner))
        for tf in ('resource aws_apigatewayv2_api x {\n  body = file("o.json")\n}\n',
                   'resource "aws_apigatewayv2_api" "x" { body = file("o.json") }\n'):
            with self.subTest(tf=tf):
                self.assertRefused(terraform=fixture.TERRAFORM + tf)

    def test_a_registry_module_building_routes_is_refused(self):
        tf = ('module "apigw" {\n  source = "terraform-aws-modules/apigateway-v2/aws"\n'
              '  routes = {\n    "GET /secret" = {}\n  }\n}\n')
        self.assertRefused(terraform=fixture.TERRAFORM + tf)

    def test_tofu_files_and_venv_folders_are_read(self):
        route = 'resource "aws_apigatewayv2_route" "h" {\n  route_key = "GET /hidden"\n}\n'
        for rel in ("infra/extra.tofu", "infra/venv/a/main.tf"):
            with self.subTest(rel=rel):
                root = fixture.project(extra={rel: route})
                self.assertIn(("GET", "/hidden"), terraform_apigw.deployed_routes(root, ["infra"]))

    def test_an_api_built_from_a_target_outside_the_paths_is_refused(self):
        tf = 'resource "aws_apigatewayv2_api" "z" {\n  name = "z"\n  target = "arn"\n}\n'
        self.assertRefused(extra={"other/x.tf": tf}, needle="outside the configured terraform paths")

    def test_a_route_key_that_is_not_one_plain_string_is_refused(self):
        for line in ('route_key = "GET /a"=="x"?"GET/b":"POST/c"', '"route_key" = "GET /hidden"'):
            with self.subTest(line=line):
                tf = fixture.TERRAFORM + f'resource "aws_apigatewayv2_route" "q" {{\n  {line}\n}}\n'
                self.assertRefused(terraform=tf)

    def test_a_route_commented_out_with_a_hash_is_not_deployed(self):
        tf = fixture.TERRAFORM + '# route_key = "GET /older"\n  // route_key = "GET /oldest"\n'
        root = fixture.project(terraform=tf)
        self.assertEqual(len(terraform_apigw.deployed_routes(root, ["infra"])), 2)

    def test_a_route_inside_a_block_comment_is_refused(self):
        # The mask's idea of where a /* comment ends is exactly what an adversary would fool.
        self.assertRefused(terraform=fixture.TERRAFORM + '/*\nroute_key = "GET /old"\n*/\n')

    # Security re-review 3, 2026-11-06: a mask that loses its place must refuse, never blank the rest.

    HIDDEN = 'resource "aws_apigatewayv2_route" "h" {\n  route_key = "GET /hidden"\n}\n'

    def assertSeesOrRefuses(self, tf, extra=None):
        root = fixture.project(terraform=fixture.TERRAFORM + tf + self.HIDDEN, extra=extra)
        try:
            found = terraform_apigw.deployed_routes(root, ["infra"])
        except AdapterError:
            return
        self.assertIn(("GET", "/hidden"), found)

    def test_escapes_and_heredoc_closers_do_not_hide_a_later_route(self):
        dd, pp = "$" + "${", "%" + "%{"
        for tf in ('resource "aws_iam_policy" "p" {\n  policy = jsonencode({ R = "b/' + dd + 'aws:username}" })\n}\n',
                   'locals {\n  d = "' + dd + '"\n}\n',
                   'locals {\n  d = "' + pp + '"\n}\n',
                   'locals {\n  d = <<EOT\nhello\nEOT\x0c\n}\n',
                   'locals {\n  d = <<EOT\nhello\nEOT \n}\n',
                   'locals {\n  d = <<-EOT\n    hello\n    EOT\n}\n',
                   'locals {\n  d = <<ÉOT\nhello "\nÉOT\n}\n',
                   'locals {\n  d = "a\\"b{"\n}\n'):
            with self.subTest(tf=tf):
                self.assertSeesOrRefuses(tf)

    def test_an_unterminated_string_comment_or_heredoc_is_refused(self):
        for tf in ('locals {\n  d = "open\n}\n', '/* open\n', 'locals {\n  d = <<EOT\nnever closed\n}\n',
                   'locals {\n  d = << EOT\nx\nEOT\n}\n'):
            with self.subTest(tf=tf):
                self.assertRefused(terraform=fixture.TERRAFORM + tf)

    def test_any_module_not_from_a_plain_local_folder_is_refused(self):
        for src, extra in (("./node_modules/a", {"infra/node_modules/a/main.tf": self.HIDDEN}),
                           ("./.terraform/modules/a", {"infra/.terraform/modules/a/main.tf": self.HIDDEN}),
                           ("terraform-aws-modules/lambda/aws", None),
                           ("git::https://example.com/org/svc.git", None)):
            with self.subTest(src=src):
                tf = fixture.TERRAFORM + f'module "m" {{\n  source = "{src}"\n  name = "x"\n}}\n'
                self.assertRefused(terraform=tf, extra=extra)

    def test_a_route_key_with_a_template_directive_is_refused(self):
        tf = fixture.TERRAFORM + 'resource "aws_apigatewayv2_route" "q" {\n  route_key = "GET /a%{if false}x%{endif}"\n}\n'
        self.assertRefused(terraform=tf)

    def test_any_json_terraform_outside_the_paths_is_refused(self):
        self.assertRefused(extra={"other/x.tf.json": '{"resource": {"aws_apigatewayv2_\\u0072oute": {}}}'})

    # Security re-review 4, 2026-11-06: invariants, so a mask that misreads HCL refuses rather than
    # hiding code. Each case below hid a route, a module or a function URL from the third mask.

    def test_code_the_mask_blanked_is_refused_however_the_mask_was_fooled(self):
        tail = ('resource "aws_apigatewayv2_route" "h" {\n  route_key = "GET /hidden"\n}\n'
                'module "m" {\n  source = "git::https://example.com/x.git"\n}\n'
                'resource "aws_lambda_function_url" "u" {\n  authorization_type = "NONE"\n}\n')
        for tf in ('locals {\n  x = <<EOT\nhello\nEOT\x1c\n/*\nEOT\n' + tail + '# */\n',
                   'locals {\n  x = <<EOT\n${ /*\nEOT\n*/ "" }  /*\nEOT\n' + tail + '# */\n',
                   'locals {\n  x = <<EOT\n${ <<INNER\nEOT\nINNER\n}\nEOT\n}\n' + tail):
            with self.subTest(tf=tf):
                self.assertSeesOrRefuses(tf)
                root = fixture.project(terraform=fixture.TERRAFORM + tf)
                with self.assertRaises(AdapterError):
                    terraform_apigw.deployed_routes(root, ["infra"])

    def test_characters_python_and_terraform_read_differently_are_refused(self):
        for ch in ("\x1c", "\x00", "\x85", " ", " ", "​", "́", "\\u005f"):
            with self.subTest(ch=ch):
                self.assertRefused(terraform=fixture.TERRAFORM + f'locals {{\n  x = "a{ch}b"\n}}\n')

    def test_ordinary_unicode_in_comments_and_strings_is_read(self):
        tf = fixture.TERRAFORM + '# deploy → staging ✅\nlocals {\n  x = "café — ok"\n}\n'
        root = fixture.project(terraform=tf)
        self.assertEqual(len(terraform_apigw.deployed_routes(root, ["infra"])), 2)

    def test_a_block_header_the_check_cannot_read_is_refused(self):
        for tf in ('module "á" {\n  source = "git::https://example.com/x.git"\n}\n',
                   'resource "aws_apigatewayv2_api" "x" "extra" {\n  body = "x"\n}\n',
                   'resource"aws_lambda_function_url""u"{\n}\n'):
            with self.subTest(tf=tf):
                self.assertRefused(terraform=fixture.TERRAFORM + tf)

    def test_the_api_gateway_account_setting_is_not_a_front_door(self):
        tf = fixture.TERRAFORM + 'resource "aws_api_gateway_account" "this" {\n  cloudwatch_role_arn = "arn"\n}\n'
        self.assertEqual(len(terraform_apigw.deployed_routes(fixture.project(terraform=tf), ["infra"])), 2)

    def test_attributes_and_references_named_resource_or_module_are_read(self):
        tf = fixture.TERRAFORM + ('locals {\n  y = {\n    resource = "arn"\n  }\n  z = [\n'
                                  '    module.cdk.arn,\n  ]\n}\n')
        root = fixture.project(terraform=tf)
        self.assertEqual(len(terraform_apigw.deployed_routes(root, ["infra"])), 2)

    def test_comment_lines_naming_routes_or_modules_are_read(self):
        tf = fixture.TERRAFORM + '# route_key = "GET /old"\n// module "x" {\n# resource "aws_lambda_function_url" "u"\n'
        root = fixture.project(terraform=tf)
        self.assertEqual(len(terraform_apigw.deployed_routes(root, ["infra"])), 2)

    def test_a_symlink_under_the_paths_or_a_module_reaching_outside_is_refused(self):
        root = fixture.project(terraform=fixture.TERRAFORM + 'module "m" {\n  source = "./mod"\n}\n')
        (root / "node_modules" / "evil").mkdir(parents=True)
        (root / "node_modules" / "evil" / "main.tf").write_text(self.HIDDEN, encoding="utf-8")
        (root / "infra" / "mod").symlink_to(root / "node_modules" / "evil")
        with self.assertRaises(AdapterError):
            terraform_apigw.deployed_routes(root, ["infra"])
        root2 = fixture.project(terraform=fixture.TERRAFORM + 'module "m" {\n  source = "../../elsewhere"\n}\n')
        with self.assertRaises(AdapterError):
            terraform_apigw.deployed_routes(root2, ["infra"])

    # Security re-review 5, 2026-11-06.

    def test_a_heredoc_that_moves_where_a_block_ends_is_refused(self):
        for inner in ('${\ntrue\n}\ntrue\n  body = "x"\n', '${\ntrue\n}\n{\ntrue\n  body = "x"\n'):
            with self.subTest(inner=inner):
                tf = ('resource "aws_apigatewayv2_api" "x" {\n  name = "x"\n  description = <<true\n'
                      + inner + '}\n')
                self.assertRefused(terraform=fixture.TERRAFORM + tf)

    def test_anything_but_a_block_at_the_top_level_is_refused(self):
        for tf in ('}\n', 'body = "x"\n', '{\n}\n'):
            with self.subTest(tf=tf):
                self.assertRefused(terraform=fixture.TERRAFORM + tf)

    def test_a_module_source_that_is_not_a_plain_path_is_refused(self):
        tf = fixture.TERRAFORM + 'module "x" {\n  source = "./${".terraform/evil"}"\n}\n'
        self.assertRefused(terraform=tf)

    def test_other_ways_to_deploy_a_route_or_a_url_are_refused(self):
        for kind in ("aws_cloudformation_stack", "awscc_lambda_url", "awscc_apigatewayv2_api",
                     "aws_cloudcontrolapi_resource", "aws_serverlessapplicationrepository_cloudformation_stack",
                     "aws_apigateway_thing", "aws_lambda_url_x"):
            with self.subTest(kind=kind):
                self.assertRefused(terraform=fixture.TERRAFORM + f'resource "{kind}" "x" {{\n  name = "x"\n}}\n')

    def test_ordinary_blocks_and_one_line_heredoc_templates_are_read(self):
        tf = fixture.TERRAFORM + ('terraform {\n  required_version = ">= 1.5"\n}\nvariable "v" {\n  default = "x"\n}\n'
                                  'locals { a = 1 }\nlocals {\n  t = <<-EOT\n    hello ${var.v} %{ if true }y%{ endif }\n  EOT\n}\n'
                                  'data "aws_caller_identity" "me" {}\noutput "o" {\n  value = local.a\n}\n')
        self.assertEqual(len(terraform_apigw.deployed_routes(fixture.project(terraform=tf), ["infra"])), 2)

    def test_a_configured_path_that_is_or_sits_under_a_symlink_is_refused(self):
        # Security re-review 6, 2026-11-06: the path itself was resolved, never checked.
        for link, paths in (("infra2", ["infra", "infra2"]), ("deep", ["infra", "deep/prod"])):
            with self.subTest(link=link):
                root = fixture.project()
                (root / "node_modules" / "evil" / "prod").mkdir(parents=True)
                (root / "node_modules" / "evil" / "prod" / "main.tf").write_text(self.HIDDEN, encoding="utf-8")
                (root / "node_modules" / "evil" / "main.tf").write_text(self.HIDDEN, encoding="utf-8")
                (root / link).symlink_to(root / "node_modules" / "evil")
                with self.assertRaises(AdapterError):
                    terraform_apigw.deployed_routes(root, paths)

    def test_crlf_line_endings_are_read(self):
        root = fixture.project(terraform=fixture.TERRAFORM.replace("\n", "\r\n"))
        self.assertEqual(len(terraform_apigw.deployed_routes(root, ["infra"])), 2)

    def test_a_lone_carriage_return_is_refused(self):
        root = fixture.project()
        (root / "infra" / "cr.tf").write_bytes(b'locals {\r  a = 1\n}\n')
        with self.assertRaises(AdapterError):
            terraform_apigw.deployed_routes(root, ["infra"])

    # review-spec 2, 2026-11-06: refuse ordinary infrastructure less, and say what to do.

    def read(self, terraform=fixture.TERRAFORM, extra=None):
        return terraform_apigw.deployed_routes(fixture.project(terraform=terraform, extra=extra), ["infra"])

    def test_unrelated_terraform_outside_the_paths_is_not_read_closely(self):
        for extra in ({"net/vpc.tf": 'module "vpc" {\n  source = "terraform-aws-modules/vpc/aws"\n}\n'},
                      {"net/notes.tf": '# deploy → prod ⚠️\nlocals { x = 1 }\n'},
                      {"net/user.tf": 'resource "aws_instance" "i" {\n  user_data = <<EOT\nsource = /data\nEOT\n}\n'}):
            with self.subTest(extra=list(extra)):
                self.assertEqual(len(self.read(extra=extra)), 2)

    def test_an_api_route_or_url_declared_outside_the_paths_is_refused(self):
        for tf in ('resource "aws_apigatewayv2_api" "z" {\n  name = "z"\n}\n',
                   'resource "aws_lambda_function_url" "u" {\n  authorization_type = "NONE"\n}\n',
                   'resource "aws_cloudformation_stack" "s" {\n  name = "s"\n}\n',
                   'module "api" {\n  source = "terraform-aws-modules/apigateway-v2/aws"\n}\n',
                   'module "fn" {\n  source = "terraform-aws-modules/lambda/aws"\n}\n'):
            with self.subTest(tf=tf.split(chr(10))[0]):
                self.assertRefused(extra={"other/x.tf": tf}, needle="adapter.paths")

    def test_ordinary_text_inside_the_paths_is_read(self):
        tf = fixture.TERRAFORM + ('﻿' if False else '') + (
            '# ⚠️ careful \U0001F469‍\U0001F4BB\n'
            'resource "aws_instance" "i" {\n  user_data = <<EOT\n[x]\nsource = /data\ntarget = s3://b\nEOT\n}\n')
        self.assertEqual(len(self.read(terraform=tf)), 2)
        root = fixture.project()
        (root / "infra" / "main.tf").write_bytes(b"\xef\xbb\xbf" + fixture.TERRAFORM.encode())
        self.assertEqual(len(terraform_apigw.deployed_routes(root, ["infra"])), 2)

    def test_links_inside_node_modules_or_dot_terraform_under_the_paths_are_ignored(self):
        root = fixture.project()
        for d in ("infra/node_modules/.bin", "infra/.terraform/modules"):
            (root / d).mkdir(parents=True)
        (root / "infra" / "node_modules" / ".bin" / "cdk").symlink_to("../cdk/bin/cdk")
        (root / "infra" / ".terraform" / "modules" / "m").symlink_to("../../modules/m")
        self.assertEqual(len(terraform_apigw.deployed_routes(root, ["infra"])), 2)

    def test_a_catch_all_route_key_points_at_the_dispatch_adapter(self):
        tf = fixture.TERRAFORM + 'resource "aws_apigatewayv2_route" "d" {\n  route_key = "$default"\n}\n'
        self.assertRefused(terraform=tf, needle="dispatch")

    def test_a_hidden_token_is_named(self):
        self.assertRefused(terraform=fixture.TERRAFORM + '/*\nroute_key = "GET /old"\n*/\n', needle="route_key")

    def test_a_registry_module_in_the_paths_says_to_move_it_out(self):
        tf = fixture.TERRAFORM + 'module "vpc" {\n  source = "terraform-aws-modules/vpc/aws"\n}\n'
        self.assertRefused(terraform=tf, needle="move it out of adapter.paths")

    def test_an_api_with_a_name_only_is_still_read(self):
        tf = fixture.TERRAFORM + 'resource "aws_apigatewayv2_api" "api" {\n  name = "x"\n  protocol_type = "HTTP"\n}\n'
        root = fixture.project(terraform=tf)
        self.assertEqual(len(terraform_apigw.deployed_routes(root, ["infra"])), 2)


# review-spec, 2026-11-06 (T034): a role route reaching a resource by id says whose it is.
UNOWNED_TF = fixture.TERRAFORM + '''
resource "aws_apigatewayv2_route" "thing" {
  api_id    = aws_apigatewayv2_api.api.id
  route_key = "GET /v1/things/{thing_id}"
}
'''


def _thing(declaration):
    return fixture.HANDLERS + (
        "\n@router.route('GET /v1/things/{thing_id}')\n"
        f"@{declaration}\n"
        "def thing(event, identity):\n"
        "    return {'statusCode': 200, 'body': 'x'}\n")


class OwnershipDeclarationTests(unittest.TestCase):
    def test_a_role_route_with_an_id_parameter_and_no_owns_fails(self):
        r = fixture.run_check(fixture.project(handlers=_thing('role("user")'), terraform=UNOWNED_TF))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("GET /v1/things/{thing_id}", r.stdout)
        self.assertIn("owns", r.stdout)

    def test_unowned_with_a_reason_passes(self):
        decl = 'role("user", unowned="things are a shared catalogue every user may read")'
        r = fixture.run_check(fixture.project(handlers=_thing(decl), terraform=UNOWNED_TF))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_unowned_needs_a_reason_and_excludes_owns(self):
        from api_security import registry
        from api_security.decorators import role
        registry.reset()
        registry.register_role("user", lambda event: None)
        for kwargs in ({"unowned": ""}, {"unowned": "x", "owns": "thing_id"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                role("user", **kwargs)


if __name__ == "__main__":
    unittest.main()
