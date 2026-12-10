# -*- coding: utf-8 -*-
"""Renumerar vistas: janela com a lista das vistas da prancha. Reordene com os botoes
Subir/Descer; os numeros sao recalculados (1, 2, 3...) na ordem da lista. Vistas marcadas
como 'sem numero' ficam em branco. Aplica em duas passadas numa unica transacao."""
from pyrevit import revit, DB, forms, script

doc = revit.doc
sheet = revit.active_view
if not isinstance(sheet, DB.ViewSheet):
    forms.alert(u"Abra uma PRANCHA antes de rodar.", exitscript=True)

PARAM = DB.BuiltInParameter.VIEWPORT_DETAIL_NUMBER


def get_num(vp):
    p = vp.get_Parameter(PARAM)
    return (p.AsString() or u"").strip() if p else u""


def sort_key(vp):
    n = get_num(vp)
    if not n:
        return (2, 0, u"")
    try:
        return (0, int(n), n)
    except ValueError:
        return (1, 0, n)


class Row(object):
    def __init__(self, vp):
        self.vp = vp
        self.atual = get_num(vp)
        self.blank = not self.atual
        self.Nome = doc.GetElement(vp.ViewId).Name
        self.Atual = self.atual or u"—"
        self.novo = u""
        self.Novo = u""
        self.Mudou = u""


XAML = u"""
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Renumerar vistas" Width="680" Height="560" MinWidth="560" MinHeight="400"
        WindowStartupLocation="CenterScreen" Background="#F3F3F3" FontFamily="Segoe UI" FontSize="13">
  <Grid Margin="14">
    <Grid.RowDefinitions>
      <RowDefinition Height="Auto"/>
      <RowDefinition Height="*"/>
      <RowDefinition Height="Auto"/>
    </Grid.RowDefinitions>
    <TextBlock Grid.Row="0" Margin="0,0,0,10" TextWrapping="Wrap" Foreground="#444"
      Text="Selecione uma vista e use Subir / Descer. Os n&#250;meros s&#227;o refeitos na ordem da lista. Vistas marcadas como 'sem n&#250;mero' ficam em branco."/>
    <Grid Grid.Row="1">
      <Grid.ColumnDefinitions>
        <ColumnDefinition Width="*"/>
        <ColumnDefinition Width="Auto"/>
      </Grid.ColumnDefinitions>
      <ListView Name="lv" Grid.Column="0" SelectionMode="Single" BorderBrush="#BBB">
        <ListView.View>
          <GridView>
            <GridViewColumn Header="Novo n&#186;" Width="70" DisplayMemberBinding="{Binding Novo}"/>
            <GridViewColumn Header="" Width="24" DisplayMemberBinding="{Binding Mudou}"/>
            <GridViewColumn Header="Atual" Width="60" DisplayMemberBinding="{Binding Atual}"/>
            <GridViewColumn Header="Vista" Width="380" DisplayMemberBinding="{Binding Nome}"/>
          </GridView>
        </ListView.View>
      </ListView>
      <StackPanel Grid.Column="1" Margin="12,0,0,0" Width="130">
        <Button Name="btn_up" Content="&#9650;  Subir" Height="32" Margin="0,0,0,8" Click="up_click"/>
        <Button Name="btn_down" Content="&#9660;  Descer" Height="32" Margin="0,0,0,8" Click="down_click"/>
        <Button Name="btn_blank" Content="Sem n&#250;mero (on/off)" Height="32" Margin="0,0,0,8" Click="blank_click"/>
        <Button Name="btn_reset" Content="Desfazer ordem" Height="32" Click="reset_click"/>
      </StackPanel>
    </Grid>
    <DockPanel Grid.Row="2" Margin="0,12,0,0" LastChildFill="False">
      <TextBlock Name="lbl" DockPanel.Dock="Left" VerticalAlignment="Center" Foreground="#444"/>
      <Button Content="Cancelar" DockPanel.Dock="Right" Width="90" Height="32" Margin="8,0,0,0" Click="cancel_click"/>
      <Button Name="btn_ok" Content="Aplicar" DockPanel.Dock="Right" Width="110" Height="32"
              FontWeight="SemiBold" Click="ok_click"/>
    </DockPanel>
  </Grid>
</Window>
"""


class RenumWin(forms.WPFWindow):
    def __init__(self, vps):
        forms.WPFWindow.__init__(self, XAML, literal_string=True)
        self.vps = vps
        self.rows = [Row(vp) for vp in vps]
        self.ok = False
        self.refresh(0)

    def refresh(self, sel):
        n = 0
        mudou = 0
        for r in self.rows:
            if r.blank:
                r.novo = u""
                r.Novo = u"—"
            else:
                n += 1
                r.novo = str(n)
                r.Novo = r.novo
            if r.novo != r.atual:
                r.Mudou = u"●"
                mudou += 1
            else:
                r.Mudou = u""
        self.lv.ItemsSource = None
        self.lv.ItemsSource = list(self.rows)
        if 0 <= sel < len(self.rows):
            self.lv.SelectedIndex = sel
        self.lbl.Text = u"{} vista(s) serão alteradas".format(mudou)

    def up_click(self, sender, args):
        i = self.lv.SelectedIndex
        if i > 0:
            self.rows[i - 1], self.rows[i] = self.rows[i], self.rows[i - 1]
            self.refresh(i - 1)

    def down_click(self, sender, args):
        i = self.lv.SelectedIndex
        if 0 <= i < len(self.rows) - 1:
            self.rows[i + 1], self.rows[i] = self.rows[i], self.rows[i + 1]
            self.refresh(i + 1)

    def blank_click(self, sender, args):
        i = self.lv.SelectedIndex
        if i >= 0:
            self.rows[i].blank = not self.rows[i].blank
            self.refresh(i)

    def reset_click(self, sender, args):
        self.rows = [Row(vp) for vp in self.vps]
        self.refresh(0)

    def ok_click(self, sender, args):
        self.ok = True
        self.Close()

    def cancel_click(self, sender, args):
        self.Close()


vps = sorted([doc.GetElement(i) for i in sheet.GetAllViewports()], key=sort_key)
if not vps:
    forms.alert(u"A prancha nao tem vistas.", exitscript=True)

win = RenumWin(vps)
win.ShowDialog()
if not win.ok:
    script.exit()

mudar = [r for r in win.rows if r.novo != r.atual]
if not mudar:
    forms.alert(u"Nada para alterar.", exitscript=True)

try:
    with revit.Transaction(u"Renumerar vistas da prancha"):
        # Passada 1: temporarios unicos (libera todos os numeros)
        for k, r in enumerate(mudar):
            r.vp.get_Parameter(PARAM).Set(u"__tmp_{}".format(k + 1))
        # Passada 2: numeros finais (vazio = sem numero)
        for r in mudar:
            r.vp.get_Parameter(PARAM).Set(r.novo)
    script.get_output().print_md(u"### Pronto! {} vistas renumeradas.".format(len(mudar)))
except Exception as ex:
    forms.alert(u"Erro ao renumerar:\n{}".format(ex))
