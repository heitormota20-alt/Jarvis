# Banco do Jarvis (Supabase)

1. Crie a conta em https://supabase.com (pode entrar com o GitHub) e um projeto chamado **Jarvis**, região **South America (São Paulo)**. Na senha do banco, use o botão **Generate a password** e guarde num lugar seguro (o Jarvis não usa essa senha).
2. **SQL Editor › New query**: cole o `schema.sql` inteiro e clique em **Run**.
3. **Authentication › Emails (Templates)** (só depois de ligar um SMTP próprio, ex.: Resend; sem SMTP o Supabase não deixa editar e manda poucos e-mails por hora):
   - *Confirm signup*: assunto `Seu código do Jarvis`, corpo = `email_confirmar.html`.
   - *Reset password*: assunto `Recuperar a senha do Jarvis`, corpo = `email_senha.html`.
   Assim o e-mail traz um **código de 6 dígitos** que a pessoa digita no próprio Jarvis (não precisa de site).
4. **Project Settings › API Keys**: copie a **Project URL** e a **Publishable key** (ou *anon public*). Essas duas vão dentro do app; a segurança vem das regras do `schema.sql`.
   Nunca coloque no app a **secret / service_role key**.

O que fica onde: e-mail e senha no Supabase Auth (protegidos); nome, nascimento, CPF, objetivos e aceite de privacidade na tabela `perfis`, que cada pessoa só vê e só muda a própria linha. O CPF não fica no `jarvis_config.json` do PC.
