
import re


AWS_SERVICE_ALIASES = {
    "codecommit": "codecommit",
    "aws codecommit": "codecommit",
    "codebuild": "codebuild",
    "aws codebuild": "codebuild",
    "codepipeline": "codepipeline",
    "aws codepipeline": "codepipeline",
    "codedeploy": "codedeploy",
    "aws codedeploy": "codedeploy",
    "s3": "s3",
    "amazon s3": "s3",
    "aws s3": "s3",
    "simple storage service": "s3",
    "ec2": "ec2",
    "amazon ec2": "ec2",
    "aws ec2": "ec2",
    "elastic compute cloud": "ec2",
    "cloudwatch": "cloudwatch",
    "amazon cloudwatch": "cloudwatch",
    "aws cloudwatch": "cloudwatch",
    "cloudformation": "cloudformation",
    "aws cloudformation": "cloudformation",
    "cloudtrail": "cloudtrail",
    "aws cloudtrail": "cloudtrail",
    "lambda": "lambda",
    "aws lambda": "lambda",
    "amazon lambda": "lambda",
    "iam": "iam",
    "aws iam": "iam",
    "identity and access management": "iam",
    "vpc": "vpc",
    "amazon vpc": "vpc",
    "aws vpc": "vpc",
    "virtual private cloud": "vpc",
    "sqs": "sqs",
    "amazon sqs": "sqs",
    "simple queue service": "sqs",
    "sns": "sns",
    "amazon sns": "sns",
    "simple notification service": "sns",
    "kms": "kms",
    "aws kms": "kms",
    "key management service": "kms",
    "rds": "rds",
    "amazon rds": "rds",
    "relational database service": "rds",
    "dynamodb": "dynamodb",
    "amazon dynamodb": "dynamodb",
    "elastic beanstalk": "elastic beanstalk",
    "aws elastic beanstalk": "elastic beanstalk",
    "eks": "eks",
    "amazon eks": "eks",
    "elastic kubernetes service": "eks",
    "ecs": "ecs",
    "amazon ecs": "ecs",
    "elastic container service": "ecs",
    "route 53": "route 53",
    "amazon route 53": "route 53",
    "api gateway": "api gateway",
    "aws api gateway": "api gateway",
    "cloudfront": "cloudfront",
    "amazon cloudfront": "cloudfront",
}


def normalize_aws_service(label: str) -> str | None:
    """Return a canonical AWS service name for recognized labels."""

    label = re.sub(r"\*\*", "", label)
    label = re.sub(r"`", "", label)
    label = label.strip().lower()

    label = re.sub(r"^(?:aws|amazon)\s+", "", label)

    label = re.sub(
        r"\s*\([^)]*\)\s*$",
        "",
        label,
    )

    label = re.sub(r"\s+", " ", label)
    label = label.strip(" .:-–—")

    if label in AWS_SERVICE_ALIASES:
        return AWS_SERVICE_ALIASES[label]

    # Also recognize labels such as:
    # "Amazon S3 — Object storage"
    # "AWS CodeBuild: Build service"
    for alias, canonical in sorted(
        AWS_SERVICE_ALIASES.items(),
        key=lambda item: len(item[0]),
        reverse=True,
    ):
        if label.startswith(alias + " "):
            return canonical

        if label.startswith(alias + ":"):
            return canonical

        if label.startswith(alias + " -"):
            return canonical

        if label.startswith(alias + " –"):
            return canonical

        if label.startswith(alias + " —"):
            return canonical

    return None


def extract_list_label(line: str) -> str | None:
    """Extract the leading label from a bullet or numbered list item."""

    match = re.match(
        r"^\s*(?:[-*+]|\d+[.)])\s+(.+?)\s*$",
        line,
    )

    if not match:
        return None

    content = match.group(1).strip()

    bold_match = re.match(r"^\*\*(.+?)\*\*", content)

    if bold_match:
        return bold_match.group(1).strip()

    content = re.split(
        r"\s+[—–-]\s+|:\s+",
        content,
        maxsplit=1,
    )[0]

    return content.strip(" *`")


def deduplicate_aws_service_list_items(answer: str) -> str:
    """
    Remove repeated AWS service entries from the same list.

    Only recognized AWS service labels are deduplicated.
    Explanations and non-AWS list items are preserved.
    """

    if not answer or not answer.strip():
        return answer

    lines = answer.splitlines()
    seen_services = set()
    result = []

    for line in lines:
        label = extract_list_label(line)

        if label is None:
            result.append(line)
            continue

        canonical = normalize_aws_service(label)

        if canonical is None:
            result.append(line)
            continue

        if canonical in seen_services:
            continue

        seen_services.add(canonical)
        result.append(line)

    cleaned = "\n".join(result)

    # Renumber numbered lists after removing duplicate entries.
    final_lines = []
    number = 0

    for line in cleaned.splitlines():
        if re.match(r"^\s*\d+[.)]\s+", line):
            number += 1
            line = re.sub(
                r"^(\s*)\d+[.)](\s+)",
                lambda match: (
                    match.group(1)
                    + str(number)
                    + match.group(2)
                ),
                line,
                count=1,
            )
        else:
            number = 0

        final_lines.append(line)

    return "\n".join(final_lines).strip()
