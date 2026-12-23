from jinja2 import Template

system_prompt_template:Template=Template(
"""You are a {{role}} assistant.
Your task is to answer the user's query using the given context.
{% if rules %}
<Rules>
{% for rule in rules %}
{{loop.index}}: {{rule}}
{% endfor %}
</Rules>
{% endif %}"""
)

user_prompt_template:Template=Template(
"""{% if search_results %}
<Context>
{% for result in search_results %}
{{loop.index}}: {{result}}
{% endfor %}
</Context>
{% endif %}
<User_Input>
{{query}}
</User_Input>
"""
)
